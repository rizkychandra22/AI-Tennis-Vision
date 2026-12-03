"""Download public Mendeley tennis landing data v4 with resumable files.

Standard library only. Preserves source folders under raw_data and verifies
every file using its official SHA-256. --verify-only makes no network calls.
"""

import argparse
import csv
import hashlib
import io
import json
import msvcrt
import time
import urllib.parse
import urllib.request
from collections import Counter
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATASET = "75m8vz7jr2"
VERSION = 4
BASE = "https://data.mendeley.com"
SOURCE = f"{BASE}/datasets/{DATASET}/{VERSION}"


@contextmanager
def single_downloader():
    """Windows OS lock is automatically released even after process termination."""
    with (ROOT / ".download.lock").open("a+b") as lock:
        if lock.seek(0, 2) == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise RuntimeError("Another Mendeley downloader is already running") from error
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def open_url(url, headers=None):
    return urllib.request.urlopen(
        urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", **(headers or {})}),
        timeout=60,
    )


def save_json(path, data):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def get_json(url):
    with open_url(url) as response:
        data = json.load(response)
    if not isinstance(data, list):
        raise ValueError("Expected a list from the public dataset API")
    return data


def safe_name(name):
    if not name or name in (".", "..") or any(c in name for c in '/\\:*?"<>|') or name.endswith((" ", ".")):
        raise ValueError(f"Unsafe source filename: {name!r}")
    return name


def get_manifest():
    folders = get_json(f"{BASE}/public-api/datasets/{DATASET}/folders/{VERSION}")
    save_json(ROOT / "folders.json", folders)
    by_id = {folder["id"]: folder for folder in folders}

    def folder_parts(folder_id):
        parts, seen = [], set()
        while folder_id and folder_id != "root":
            if folder_id in seen:
                raise ValueError("Cycle in dataset folder hierarchy")
            seen.add(folder_id)
            folder = by_id[folder_id]
            parts.insert(0, safe_name(folder["name"]))
            folder_id = folder.get("parent_id")
        return parts

    def list_files(folder_id):
        items, start = [], 0
        while True:
            query = urllib.parse.urlencode({"folder_id": folder_id, "version": VERSION, "$start": start, "$limit": 1000})
            page = get_json(f"{BASE}/public-api/datasets/{DATASET}/files?{query}")
            items.extend(page)
            if len(page) < 1000:
                break
            start += len(page)
        for item in items:
            item["relative_path"] = "/".join(folder_parts(item.get("folder_id")) + [safe_name(item["filename"])])
        return items

    files = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for group in pool.map(list_files, ["root", *by_id]):
            files.extend(group)
    counts = Counter(Path(item["filename"]).suffix.lower() for item in files)
    if counts != {".mp4": 472, ".csv": 4}:
        raise ValueError(f"Unexpected version 4 manifest counts: {dict(counts)}")
    if len({item["relative_path"].casefold() for item in files}) != len(files):
        raise ValueError("Duplicate source paths")
    save_json(ROOT / "source_manifest.json", files)
    save_json(ROOT / "root_files.json", [item for item in files if not item.get("folder_id")])
    print(f"Source manifest: {len(files)} files, {sum(item['content_details']['size'] for item in files):,} bytes", flush=True)
    return files


def valid_file(path, details):
    if not path.is_file() or path.stat().st_size != details["size"]:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == details["sha256_hash"]


def local_path(item):
    base = (ROOT / "raw_data").resolve()
    target = base.joinpath(*item["relative_path"].split("/")).resolve()
    if not target.is_relative_to(base):
        raise ValueError(f"File path escapes dataset directory: {target!s} (base: {base!s})")
    return target


def download_file(item, verify_only=False):
    target = local_path(item)
    details = item["content_details"]
    if target.exists():
        if valid_file(target, details):
            return details["size"]
        raise ValueError(f"Existing file failed checksum: {item['relative_path']}")
    if verify_only:
        raise FileNotFoundError(item["relative_path"])
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + ".part")
    last_error = None
    for attempt in range(3):
        try:
            offset = partial.stat().st_size if partial.exists() else 0
            if offset > details["size"]:
                # Only our generated temporary transfer file is reset.
                partial.write_bytes(b"")
                offset = 0
            if offset < details["size"]:
                with open_url(details["download_url"], {"Range": f"bytes={offset}-"} if offset else {}) as response:
                    if offset and response.status == 206:
                        if not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                            raise ValueError("Inconsistent resume range")
                        mode = "ab"
                    else:
                        mode = "wb"
                    if "html" in response.headers.get("Content-Type", "").lower():
                        raise ValueError("Received HTML instead of dataset file")
                    with partial.open(mode) as stream:
                        while chunk := response.read(256 * 1024):
                            stream.write(chunk)
            if not valid_file(partial, details):
                # Keep truncated transfers resumable; restart corrupt full files.
                if partial.stat().st_size >= details["size"]:
                    partial.write_bytes(b"")
                raise ValueError("Downloaded file size or SHA-256 mismatch")
            partial.rename(target)
            return details["size"]
        except Exception as error:
            last_error = error
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"{item['relative_path']}: {last_error}")


def annotation_summary(files):
    result = []
    for item in files:
        if not item["filename"].endswith(".csv"):
            continue
        data = local_path(item).read_text(encoding="utf-8-sig")
        rows = [row for row in csv.reader(io.StringIO(data)) if row and any(cell.strip() for cell in row)]
        result.append({
            "path": item["relative_path"],
            "header": rows[0],
            "records": len(rows) - 1,
            "negative_distance_records": sum(any(float(v) < 0 for v in row[1:3]) for row in rows[1:]),
            "source_sha256": item["content_details"]["sha256_hash"],
        })
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--workers", type=int, default=8, choices=range(1, 33))
    parser.add_argument("--shots", choices=("all", "straight"), default="all",
                        help="Download only Straight Shot videos and their CSVs, or the full dataset")
    args = parser.parse_args()
    manifest_path = ROOT / "source_manifest.json"
    if manifest_path.exists():
        files = json.loads(manifest_path.read_text(encoding="utf-8"))
    elif args.verify_only:
        raise FileNotFoundError("source_manifest.json is required for offline verification")
    else:
        files = get_manifest()
    all_files = files
    if args.shots == "straight":
        files = [item for item in all_files if "/Straight Shot/" in item["relative_path"]
                 or (item["filename"].endswith(".csv") and "Straight Shot" in item["filename"])]
    if not args.verify_only:
        # Create the shared root before concurrent Windows path resolution.
        (ROOT / "raw_data").mkdir(parents=True, exist_ok=True)
        for item in files:
            local_path(item).parent.mkdir(parents=True, exist_ok=True)
    files.sort(key=lambda item: (not item["filename"].endswith(".csv"), item["relative_path"]))
    report = {
        "source_url": SOURCE,
        "doi": f"10.17632/{DATASET}.{VERSION}",
        "version": VERSION,
        "license_as_declared_by_source": "CC BY 4.0",
        "status": "verifying" if args.verify_only else "downloading",
        "selected_shots": args.shots,
        "dataset_expected_files": len(all_files),
        "expected_files": len(files),
        "expected_bytes": sum(item["content_details"]["size"] for item in files),
        "verified_files": 0,
        "verified_bytes": 0,
        "errors": [],
        "validation_scope": "File sizes and official SHA-256 for every file; video decoding and annotation accuracy not evaluated",
    }

    def persist():
        report["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
        save_json(ROOT / "download_inventory.json", report)

    persist()
    report_at = time.monotonic()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(download_file, item, args.verify_only): item for item in files}
        for future in as_completed(futures):
            item = futures[future]
            try:
                report["verified_bytes"] += future.result()
                report["verified_files"] += 1
            except Exception as error:
                report["errors"].append({"path": item["relative_path"], "error": str(error)})
                print(f"Failed: {item['relative_path']}: {error}", flush=True)
            persist()
            if time.monotonic() - report_at >= 10 or report["verified_files"] == len(files):
                print(f"Verified {report['verified_files']}/{len(files)} files, {report['verified_bytes']/10**6:.1f} MB; errors: {len(report['errors'])}", flush=True)
                report_at = time.monotonic()
    report["selected_scope_complete"] = not report["errors"]
    if not report["errors"]:
        report["annotations"] = annotation_summary(files)
        report["file_counts"] = dict(Counter(Path(item["filename"]).suffix.lower() for item in files))
    # Account for other groups already present when stopping after a selection.
    present = [item for item in all_files if valid_file(local_path(item), item["content_details"])]
    report["dataset_verified_files"] = len(present)
    report["dataset_verified_bytes"] = sum(item["content_details"]["size"] for item in present)
    present_ids = {item["id"] for item in present}
    report["pending_files"] = [item["relative_path"] for item in all_files if item["id"] not in present_ids]
    report["status"] = "downloaded_verified" if len(present) == len(all_files) and not report["errors"] else "partial"
    persist()
    inventory_path = ROOT.parent / "dataset_inventory.json"
    if inventory_path.exists():
        inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
        for entry in inventory["datasets"]:
            if entry["id"] == "mendeley_landing_points":
                entry["download_status"] = report["status"]
                entry["verified_files"] = report["dataset_verified_files"]
                entry["verified_bytes"] = report["dataset_verified_bytes"]
        save_json(inventory_path, inventory)
    print(json.dumps(report, indent=2), flush=True)
    if report["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    with single_downloader():
        main()
