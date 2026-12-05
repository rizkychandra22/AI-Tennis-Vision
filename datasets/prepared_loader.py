"""Read prepared manifests and apply documented, non-destructive transforms."""

import json
from pathlib import Path

import cv2
import numpy as np

BACKEND_ROOT = Path(__file__).resolve().parents[1]
MANIFEST_ROOT = Path(__file__).resolve().parent / "prepared"


def contained_path(root, relative):
    root = Path(root).resolve()
    target = (root / relative).resolve()
    if not target.is_relative_to(root):
        raise ValueError("Path escapes the permitted root")
    return target


def iter_samples(dataset, split=None, eligible_only=False, manifest_root=MANIFEST_ROOT):
    if dataset not in {"tracknet", "court_keypoints", "mendeley"}:
        raise ValueError("Unknown prepared dataset")
    with (Path(manifest_root) / f"{dataset}.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            if split is not None and record["split"] != split:
                continue
            if eligible_only and not record.get("eligible", False):
                continue
            yield record


def load_bgr(relative, size_wh=(640, 360), root=BACKEND_ROOT):
    image = cv2.imdecode(np.fromfile(contained_path(root, relative), dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Cannot decode {relative}")
    resized = cv2.resize(image, tuple(size_wh), interpolation=cv2.INTER_LINEAR)
    return resized.astype(np.float32).transpose(2, 0, 1) / 255.0


def scaled_points(points, source_wh, target_wh):
    if points is None:
        return None
    width, height = source_wh
    if width <= 0 or height <= 0:
        raise ValueError("Invalid source dimensions")
    return [[x * target_wh[0] / width, y * target_wh[1] / height] for x, y in points]


def load_tracknet_window(record, size_wh=(640, 360), root=BACKEND_ROOT):
    context = record.get("temporal_context")
    if record.get("dataset") != "tracknet" or not record.get("eligible") or not context or len(context) != 3:
        raise ValueError("A valid, contiguous three-frame TrackNet sample is required")
    inputs = np.concatenate([load_bgr(p, size_wh, root) for p in context], axis=0)
    point = record["point_px"]
    target = {
        "visibility": record["visibility"],
        "trajectory_status": record["trajectory_status"],
        "point_px": None if point is None else scaled_points([point], [record["width"], record["height"]], size_wh)[0],
    }
    return inputs, target


def load_court_sample(record, size_wh=(640, 360), root=BACKEND_ROOT):
    if record.get("dataset") != "court_keypoints" or not record.get("eligible"):
        raise ValueError("A valid Court Keypoints sample is required")
    image = load_bgr(record["path"], size_wh, root)
    points = scaled_points(record["keypoints_px"], [record["width"], record["height"]], size_wh)
    return image, np.asarray(points, dtype=np.float32)
