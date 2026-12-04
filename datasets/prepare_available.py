"""Extract, decode, audit, and prepare the three locally available datasets.

No network, training, or application imports. Original archives/media are kept.
Run with the backend virtual environment; OpenCV, NumPy, PyAV, Pillow required.
"""

import argparse
import csv
import hashlib
import json
import math
import platform
import re
import shutil
import stat
import zlib
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

import av
import cv2
import numpy as np
from PIL import Image, ImageDraw

from prepared_loader import contained_path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT.parent
OUT = ROOT / "prepared"
CONFIG_PATH = ROOT / "preparation_config.json"
CSV_GROUPS = {
    "Indoor Field - Crosscourt Shot.csv": "Indoor Field/Cross-court Shot",
    "Indoor Field - Straight Shot.csv": "Indoor Field/Straight Shot",
    "Outdoor Field - Straight Shot.csv": "Outdoor Field/Straight Shot",
    "Outdoot Field - Crosscourt Shot.csv": "Outdoor Field/Cross-court Shot",
}


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(path)


def save_jsonl(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
    temp.replace(path)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def archive_target(destination, info):
    name = info.filename
    parts = PurePosixPath(name).parts
    if not parts or name.startswith(("/", "\\")) or "\\" in name or any(p in {".", ".."} or ":" in p for p in parts):
        raise ValueError(f"Unsafe archive member: {name}")
    if stat.S_ISLNK(info.external_attr >> 16):
        raise ValueError(f"Archive symlink refused: {name}")
    return contained_path(destination, Path(*parts))


def safe_extract(archive_path, destination):
    destination.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive_path) as archive:
        entries = [info for info in archive.infolist() if not info.is_dir()]
        targets = [archive_target(destination, info) for info in entries]
        if len({str(path).casefold() for path in targets}) != len(targets):
            raise ValueError("Case-insensitive archive path collision")
        required = sum(info.file_size for info, target in zip(entries, targets) if not target.exists())
        if shutil.disk_usage(destination).free < required + 2 * 1024**3:
            raise OSError("Insufficient disk space for safe extraction")
        for index, (info, target) in enumerate(zip(entries, targets), 1):
            if target.exists():
                crc = 0
                with target.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        crc = zlib.crc32(chunk, crc)
                if target.stat().st_size != info.file_size or (crc & 0xffffffff) != info.CRC:
                    raise ValueError(f"Existing extracted file differs from archive: {target}")
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                partial = target.with_suffix(target.suffix + ".part")
                with archive.open(info) as source, partial.open("wb") as output:
                    shutil.copyfileobj(source, output, 1024 * 1024)
                partial.replace(target)
            if index % 2000 == 0:
                print(f"Extracted/verified {archive_path.name}: {index}/{len(entries)}", flush=True)
    return {"archive": archive_path.relative_to(BACKEND).as_posix(), "archive_sha256": digest(archive_path),
            "destination": destination.relative_to(BACKEND).as_posix(), "files": len(entries), "extracted_crc_verified": True}


def image_audit(relative):
    try:
        raw = contained_path(BACKEND, relative).read_bytes()
        image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("image decoder returned no pixels")
        h, w = image.shape[:2]
        gray = cv2.cvtColor(cv2.resize(image, (9, 8)), cv2.COLOR_BGR2GRAY)
        bits = (gray[:, 1:] > gray[:, :-1]).reshape(-1)
        dhash = sum(int(value) << index for index, value in enumerate(bits))
        pixel_hash = hashlib.sha256(f"{w}x{h}:".encode() + image.tobytes()).hexdigest()
        return {"decode_ok": True, "width": w, "height": h, "sha256": hashlib.sha256(raw).hexdigest(),
                "pixel_sha256": pixel_hash, "dhash": f"{dhash:016x}"}
    except Exception as error:
        return {"decode_ok": False, "error": str(error)}


def audit_images(records, workers, reuse_manifest=None):
    paths = sorted({record["path"] for record in records})
    audits = {}
    cached = {}
    if reuse_manifest is not None:
        with reuse_manifest.open(encoding='utf-8') as stream:
            cached = {r['path']: r for r in (json.loads(line) for line in stream)}

    def inspect(path):
        previous = cached.get(path)
        if previous and previous.get('decode_ok'):
            try:
                if digest(contained_path(BACKEND, path)) == previous['sha256']:
                    return {key: previous[key] for key in ('decode_ok', 'width', 'height', 'sha256', 'pixel_sha256', 'dhash')}
            except (OSError, ValueError, KeyError):
                pass
        return image_audit(path)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for index, (path, audit) in enumerate(zip(paths, pool.map(inspect, paths)), 1):
            audits[path] = audit
            if index % 2000 == 0:
                print(f"Audited images: {index}/{len(paths)}", flush=True)
    for record in records:
        record.update(audits[record["path"]])
    return audits


def assign_splits(records, seed, ratios, linked_groups=()):
    """Keep source groups and exact decoded-image duplicates in one split."""
    groups = sorted({record["group_id"] for record in records})
    parents = {group: group for group in groups}

    def find(group):
        while parents[group] != group:
            parents[group] = parents[parents[group]]
            group = parents[group]
        return group

    for linked in linked_groups:
        if not linked or any(group not in parents for group in linked):
            raise ValueError(f'Unknown source group in reviewed link: {linked}')
        for group in linked[1:]:
            a, b = find(linked[0]), find(group)
            parents[max(a, b)] = min(a, b)
    seen = {}
    for record in records:
        key = record.get("pixel_sha256")
        if key:
            group = record["group_id"]
            if key in seen:
                a, b = find(group), find(seen[key])
                parents[max(a, b)] = min(a, b)
            else:
                seen[key] = group
    components = sorted({find(group) for group in groups}, key=lambda g: hashlib.sha256(f"{seed}:{g}".encode()).hexdigest())
    if len(components) < 3:
        raise ValueError("At least three independent groups needed for three-way split")
    n_train = max(1, min(len(components) - 2, int(len(components) * ratios["train"])))
    n_val = max(1, min(len(components) - n_train - 1, int(len(components) * ratios["validation"])))
    mapping = {group: "train" if i < n_train else "validation" if i < n_train + n_val else "test"
               for i, group in enumerate(components)}
    group_map = {group: mapping[find(group)] for group in groups}
    for record in records:
        record["split"] = group_map[record["group_id"]]
    return {"group_to_split": group_map, "source_groups": len(groups), "independent_components": len(components),
            "component_counts": dict(Counter(mapping.values())), "sample_counts": dict(Counter(r["split"] for r in records))}


def point_is_valid(point, width, height):
    return point is not None and len(point) == 2 and all(math.isfinite(v) for v in point) and 0 <= point[0] < width and 0 <= point[1] < height


def temporal_context(record, by_clip_frame):
    previous = [by_clip_frame.get((record["clip_id"], record["frame_idx"] - delta)) for delta in range(3)]
    if not all(item and item.get("eligible") and item["split"] == record["split"] for item in previous):
        return None
    return [item["path"] for item in previous]


def prepare_tracknet(config, reuse_audit=False):
    base = ROOT / "tracknet/raw_data/Dataset"
    records = []
    for label in sorted(base.glob("game*/Clip*/Label.csv")):
        clip = label.parent.relative_to(base).as_posix()
        with label.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                vis = int(row["visibility"])
                point = None if vis == 0 else [float(row["x-coordinate"]), float(row["y-coordinate"])]
                state = int(row["status"]) if row["status"] else None
                index = int(Path(row["file name"]).stem)
                records.append({"dataset": "tracknet", "id": f"{clip}/{index}", "group_id": clip.split('/')[0],
                                "clip_id": clip, "frame_idx": index, "timestamp_s": index / config["tracknet"]["fps_from_source_document"],
                                "timestamp_basis": "source_document_fps_not_capture_pts", "path": (label.parent / row["file name"]).relative_to(BACKEND).as_posix(),
                                "visibility": vis, "trajectory_status": state, "point_px": point})
    audit_images(records, config["image_workers"], OUT/'tracknet.jsonl' if reuse_audit else None)
    split = assign_splits(records, config["seed"], config["split_ratios"])
    for record in records:
        valid = record["decode_ok"] and record["visibility"] in range(4) and record["trajectory_status"] in (None, 0, 1, 2)
        if record["visibility"] != 0:
            valid = valid and point_is_valid(record["point_px"], record.get("width", 0), record.get("height", 0))
        record["eligible"] = bool(valid)
        record["point_normalized"] = [record['point_px'][0] / record['width'], record['point_px'][1] / record['height']] if valid and record['point_px'] else None
    lookup = {(record["clip_id"], record["frame_idx"]): record for record in records}
    for record in records:
        record["temporal_context"] = temporal_context(record, lookup)
    save_jsonl(OUT / "tracknet.jsonl", records)
    save_json(OUT / "tracknet_splits.json", split)
    return records, split


def prepare_court(config, reuse_audit=False):
    base = ROOT / "court_keypoints/raw_data/data"
    records = []
    original_groups = {}
    for original in ("train", "val"):
        data = json.loads((base / f"data_{original}.json").read_text(encoding="utf-8"))
        original_groups[original] = {item["id"].rsplit('_', 1)[0] for item in data}
        for item in data:
            records.append({"dataset": "court_keypoints", "id": item["id"], "group_id": item["id"].rsplit('_', 1)[0],
                            "original_split": original, "path": (base / "images" / (item["id"] + ".png")).relative_to(BACKEND).as_posix(),
                            "keypoints_px": item["kps"], "source_metric": item.get("metric")})
    audit_images(records, config["image_workers"], OUT/'court_keypoints.jsonl' if reuse_audit else None)
    links = config['court_keypoints'].get('reviewed_group_links', [])
    split = assign_splits(records, config["seed"], config["split_ratios"], linked_groups=links)
    split['reviewed_group_links'] = links
    split["original_train_val_source_group_overlap"] = len(original_groups['train'] & original_groups['val'])
    for record in records:
        points = record["keypoints_px"]
        finite = len(points) == 14 and all(len(p) == 2 and all(math.isfinite(v) for v in p) for p in points)
        record["eligible"] = bool(record["decode_ok"] and finite)
        record["out_of_image_keypoints"] = sum(not point_is_valid(p, record.get('width', 0), record.get('height', 0)) for p in points)
        record["keypoints_normalized"] = [[x / record['width'], y / record['height']] for x, y in points] if record['eligible'] else None
    save_jsonl(OUT / "court_keypoints.jsonl", records)
    save_json(OUT / "court_keypoints_splits.json", split)
    return records, split


def video_audit(item):
    relative = "datasets/landing_points/raw_data/" + item["relative_path"]
    path = contained_path(BACKEND, relative)
    result = {"path": relative, "source_path": item["relative_path"], "decode_ok": False}
    try:
        actual_hash = digest(path)
        result["source_sha256_ok"] = actual_hash == item['content_details']['sha256_hash']
        result["sha256"] = actual_hash
        count, missing, backwards = 0, 0, 0
        first, last, previous = None, None, None
        intervals = []
        with av.open(str(path)) as container:
            stream = container.streams.video[0]
            stream.codec_context.thread_count = 1
            result.update(width=stream.codec_context.width, height=stream.codec_context.height,
                          fps=float(stream.average_rate) if stream.average_rate else None,
                          declared_frames=stream.frames, time_base=str(stream.time_base), codec=stream.codec_context.name)
            for frame in container.decode(stream):
                count += 1
                if frame.pts is None:
                    missing += 1
                    continue
                timestamp = float(frame.pts * frame.time_base)
                if first is None:
                    first = timestamp
                if previous is not None:
                    delta = timestamp - previous
                    backwards += int(delta <= 0)
                    intervals.append(delta)
                previous = last = timestamp
        result.update(decode_ok=count > 0, decoded_frames=count, missing_pts=missing, nonincreasing_pts=backwards,
                      first_pts_s=first, last_pts_s=last, frame_interval_min_s=min(intervals) if intervals else None,
                      frame_interval_max_s=max(intervals) if intervals else None,
                      declared_count_matches=(not result['declared_frames'] or count == result['declared_frames']))
    except Exception as error:
        result["error"] = str(error)
    return result


def prepare_mendeley(config):
    manifest = json.loads((ROOT / "landing_points/source_manifest.json").read_text(encoding='utf-8'))
    videos = [item for item in manifest if item['filename'].endswith('.mp4')]
    audits = []
    with ThreadPoolExecutor(max_workers=config['video_workers']) as pool:
        for index, result in enumerate(pool.map(video_audit, videos), 1):
            audits.append(result)
            if index % 20 == 0:
                print(f"Fully decoded videos: {index}/{len(videos)}", flush=True)
    save_jsonl(OUT / 'video_audit.jsonl', audits)
    lookup = {}
    for audit in audits:
        p = PurePosixPath(audit['source_path'])
        index = int(re.search(r'(\d+)$', p.stem).group(1))
        key = (str(p.parent.parent), p.parent.name, index)
        if key in lookup:
            raise ValueError(f'Duplicate shot/view key: {key}')
        lookup[key] = audit
    records = []
    for filename, category in CSV_GROUPS.items():
        with (ROOT/'landing_points/raw_data'/filename).open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        for row in rows:
            index = int(row['Index'])
            pair = {view: lookup[(category, view, index)] for view in ('Side-View', 'Top-View')}
            side, top = pair.values()
            metadata_match = all(side.get(key) == top.get(key) for key in ('decoded_frames', 'fps', 'first_pts_s', 'last_pts_s'))
            distances = [float(row['To-Closest-Doubles-Sideline-Distance (m)']), float(row['To-Baseline-Distance (m)'])]
            good = all(v['decode_ok'] and v.get('source_sha256_ok') and v.get('declared_count_matches') and not v.get('missing_pts') and not v.get('nonincreasing_pts') for v in pair.values())
            records.append({'dataset': 'mendeley', 'id': f'{category}/{index}', 'group_id': category, 'shot_index': index,
                            'split': 'test', 'eligible': bool(good and all(math.isfinite(v) for v in distances)),
                            'views': {view: value['path'] for view, value in pair.items()}, 'distances_m': {'closest_doubles_sideline': distances[0], 'baseline': distances[1]},
                            'has_negative_distance': any(v < 0 for v in distances), 'source_csv': filename,
                            'pair_metadata_match': metadata_match, 'pair_identical_sha256': side.get('sha256') == top.get('sha256'),
                            'visual_synchronization_verified': False, 'contact_frame_idx': None, 'reference_speed_kmh': None})
    save_jsonl(OUT / 'mendeley.jsonl', records)
    return records, audits


def similarity_report(records):
    exact, perceptual = defaultdict(list), defaultdict(list)
    for record in records:
        if record.get('pixel_sha256'):
            exact[record['pixel_sha256']].append(record)
            perceptual[record['dhash']].append(record)
    crossings = [items for items in perceptual.values() if len({r['split'] for r in items}) > 1]
    exact_cross = [items for items in exact.values() if len({r['split'] for r in items}) > 1]
    return {'exact_duplicate_sets': sum(len(items) > 1 for items in exact.values()),
            'exact_duplicate_sets_crossing_splits': len(exact_cross),
            'dhash_equal_sets_crossing_splits': len(crossings),
            'dhash_candidate_examples': [[{'id': r['id'], 'group_id': r['group_id'], 'split': r['split']} for r in items[:6]] for items in crossings[:20]],
            'method_limit': 'Equal 64-bit dHash is a review signal, not proof of duplicate imagery; broader near-duplicate/camera overlap still needs review.'}


def contact_sheet(records, output, kind):
    selected = []
    if kind == 'tracknet':
        for visibility in range(4):
            pool = [r for r in records if r.get('eligible') and r['visibility'] == visibility]
            selected.extend(pool[:2])
    else:
        seen = set()
        for record in records:
            if record.get('eligible') and record['group_id'] not in seen:
                selected.append(record)
                seen.add(record['group_id'])
            if len(selected) == 8:
                break
    canvas = Image.new('RGB', (1280, 4 * 400), 'white')
    draw = ImageDraw.Draw(canvas)
    for i, record in enumerate(selected):
        raw = np.fromfile(contained_path(BACKEND, record['path']), dtype=np.uint8)
        image = cv2.imdecode(raw, cv2.IMREAD_COLOR)
        image = cv2.resize(image, (640, 360))
        points = record.get('keypoints_normalized') or ([record['point_normalized']] if record.get('point_normalized') else [])
        for idx, (x, y) in enumerate(points):
            center = (round(x * 640), round(y * 360))
            cv2.circle(image, center, 7, (0, 0, 255), 2)
            if kind == 'court':
                cv2.putText(image, str(idx), center, cv2.FONT_HERSHEY_SIMPLEX, .45, (0, 0, 255), 1)
        x0, y0 = (i % 2) * 640, (i // 2) * 400
        canvas.paste(Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB)), (x0, y0))
        draw.text((x0 + 5, y0 + 362), record['id'] + (f" visibility={record['visibility']}" if kind == 'tracknet' else ''), fill='black')
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output)
    return [record['id'] for record in selected]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', choices=('all', 'extract', 'images', 'videos'), default='all')
    parser.add_argument('--reuse-image-audit', action='store_true', help='Reuse decoded image metadata only when current file SHA-256 matches the prior manifest; changed files are decoded again')
    args = parser.parse_args()
    cv2.setNumThreads(1)
    config = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    OUT.mkdir(exist_ok=True)
    if args.stage in ('all', 'extract'):
        provenance = []
        for archive, destination in [('tracknet/Dataset.zip', 'tracknet/raw_data'), ('court_keypoints/tennis_court_det_dataset.zip', 'court_keypoints/raw_data')]:
            provenance.append(safe_extract(ROOT/archive, ROOT/destination))
        save_json(OUT/'extraction_report.json', provenance)
    if args.stage in ('all', 'images'):
        report = {}
        for name, function in [('tracknet', prepare_tracknet), ('court_keypoints', prepare_court)]:
            records, splits = function(config, reuse_audit=args.reuse_image_audit)
            report[name] = {'samples': len(records), 'decode_failures': [r['id'] for r in records if not r['decode_ok']],
                            'ineligible_records': [r['id'] for r in records if not r['eligible']],
                            'dimensions': dict(Counter(f"{r.get('width')}x{r.get('height')}" for r in records)),
                            'split_sample_counts': splits['sample_counts'], 'similarity': similarity_report(records)}
            if name == 'tracknet':
                report[name]['usable_temporal_windows'] = sum(r['temporal_context'] is not None for r in records)
            else:
                report[name]['original_source_video_overlap'] = splits['original_train_val_source_group_overlap']
                report[name]['records_with_out_of_image_keypoints'] = sum(r['out_of_image_keypoints'] > 0 for r in records)
            report[name]['visual_review_sample_ids'] = contact_sheet(records, OUT/'.cache'/f'{name}_review.jpg', 'tracknet' if name == 'tracknet' else 'court')
        save_json(OUT/'image_audit_summary.json', report)
    if args.stage in ('all', 'videos'):
        records, videos = prepare_mendeley(config)
        report = {'videos': len(videos), 'shots': len(records), 'decoded_frames': sum(v.get('decoded_frames', 0) for v in videos),
                  'decode_failures': [v for v in videos if not v['decode_ok']],
                  'integrity_failures': [v['path'] for v in videos if not v.get('source_sha256_ok')],
                  'timestamp_or_count_issues': [v['path'] for v in videos if v.get('missing_pts') or v.get('nonincreasing_pts') or not v.get('declared_count_matches')],
                  'fps_distribution': dict(Counter(str(v.get('fps')) for v in videos)),
                  'dimensions': dict(Counter(f"{v.get('width')}x{v.get('height')}" for v in videos)),
                  'pair_metadata_mismatches': [r['id'] for r in records if not r['pair_metadata_match']],
                  'identical_view_pairs': [r['id'] for r in records if r['pair_identical_sha256']],
                  'negative_distance_shots': sum(r['has_negative_distance'] for r in records),
                  'ineligible_shots': [r['id'] for r in records if not r['eligible']],
                  'split_policy': 'test only; paired views never separated', 'visual_synchronization_verified': False}
        save_json(OUT/'video_audit_summary.json', report)
    save_json(OUT/'preparation_run.json', {'updated_at_utc': datetime.now(timezone.utc).isoformat(),
              'last_completed_stage': args.stage, 'reused_image_audit_with_hash_check': args.reuse_image_audit,
              'config_sha256': digest(CONFIG_PATH), 'script_sha256': digest(Path(__file__)),
              'versions': {'python': platform.python_version(), 'opencv': cv2.__version__, 'numpy': np.__version__, 'av': av.__version__},
              'scope': 'Structural data preparation, full media decode, deterministic grouped splits; no training or deployment accuracy claim'})
    print(f'Preparation finished: {args.stage}', flush=True)


if __name__ == '__main__':
    main()
