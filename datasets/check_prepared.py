"""Check real manifest invariants and exercise loaders on each split, offline."""

import json
from collections import defaultdict
from datetime import datetime, timezone

import av
import numpy as np
from PIL import Image, ImageDraw

from prepare_available import OUT, save_json
from prepared_loader import BACKEND_ROOT, contained_path, iter_samples, load_court_sample, load_tracknet_window


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_images(dataset):
    records = list(iter_samples(dataset))
    groups, pixels = defaultdict(set), defaultdict(set)
    by_path = {r['path']: r for r in records}
    for record in records:
        require(contained_path(BACKEND_ROOT, record['path']).is_file(), f"Missing image: {record['id']}")
        groups[record['group_id']].add(record['split'])
        if record.get('pixel_sha256'):
            pixels[record['pixel_sha256']].add(record['split'])
        if dataset == 'tracknet' and record['temporal_context']:
            for offset, path in enumerate(record['temporal_context']):
                previous = by_path[path]
                require(previous['clip_id'] == record['clip_id'] and previous['split'] == record['split']
                        and previous['frame_idx'] == record['frame_idx'] - offset and previous['eligible'],
                        f"Invalid temporal context: {record['id']}")
    require(all(len(v) == 1 for v in groups.values()), f'{dataset}: source group leakage')
    require(all(len(v) == 1 for v in pixels.values()), f'{dataset}: exact pixel leakage')
    checks = []
    for split in ('train', 'validation', 'test'):
        eligible = [r for r in records if r['eligible'] and r['split'] == split]
        if dataset == 'tracknet':
            selected = next(r for r in eligible if r['temporal_context'])
            inputs, target = load_tracknet_window(selected)
            require(inputs.shape == (9, 360, 640), 'Incorrect TrackNet shape')
        else:
            selected = eligible[0]
            inputs, target = load_court_sample(selected)
            require(inputs.shape == (3, 360, 640) and target.shape == (14, 2), 'Incorrect court shape')
            require(np.isfinite(target).all(), 'Nonfinite keypoint')
        require(inputs.dtype == np.float32 and np.isfinite(inputs).all()
                and inputs.min() >= 0 and inputs.max() <= 1, 'Invalid normalized input')
        checks.append({'split': split, 'sample_id': selected['id'], 'shape': list(inputs.shape)})
    return {'records_checked': len(records), 'source_groups': len(groups),
            'group_and_exact_pixel_split_checks_passed': True, 'loader_checks': checks}


def review_mendeley(records):
    selected, seen = [], set()
    for record in records:
        if record['group_id'] not in seen and record['eligible']:
            selected.append(record)
            seen.add(record['group_id'])
    audits = {r['path']: r for r in (json.loads(line) for line in (OUT / 'video_audit.jsonl').read_text(encoding='utf-8').splitlines())}
    canvas = Image.new('RGB', (1280, 400 * len(selected)), 'white')
    draw = ImageDraw.Draw(canvas)
    samples = []
    for row, record in enumerate(selected):
        for col, (view, path) in enumerate(record['views'].items()):
            index = audits[path]['decoded_frames'] // 2
            with av.open(str(contained_path(BACKEND_ROOT, path))) as video:
                for frame_index, frame in enumerate(video.decode(video=0)):
                    if frame_index == index:
                        canvas.paste(frame.to_image().resize((640, 360)), (col * 640, row * 400))
                        break
            draw.text((col * 640 + 5, row * 400 + 362), f"{record['id']} {view} frame={index}", fill='black')
            samples.append({'shot': record['id'], 'view': view, 'frame_index': index})
    output = OUT / '.cache/mendeley_review.jpg'
    output.parent.mkdir(exist_ok=True)
    canvas.save(output)
    return samples


def main():
    report = {name: check_images(name) for name in ('tracknet', 'court_keypoints')}
    records = list(iter_samples('mendeley'))
    require(len({r['id'] for r in records}) == len(records), 'Duplicate shot IDs')
    paths = []
    for record in records:
        require(record['split'] == 'test' and set(record['views']) == {'Side-View', 'Top-View'}, 'Invalid view pair')
        for path in record['views'].values():
            require(contained_path(BACKEND_ROOT, path).is_file(), f'Missing view: {path}')
            paths.append(path)
    require(len(paths) == len(set(paths)), 'Video shared across different shots/views')
    require(len(records) > 0, 'No Mendeley records')
    report['mendeley'] = {'shots_checked': len(records), 'unique_views': len(paths),
                          'review_frame_samples': review_mendeley(records)}
    report.update(status='passed', checked_at_utc=datetime.now(timezone.utc).isoformat(),
                  scope='Manifest invariants and representative loader execution, not model accuracy or visual synchronization')
    save_json(OUT / 'validation_report.json', report)
    print('Manifest invariants and all six split/loader checks passed.')


if __name__ == '__main__':
    main()
