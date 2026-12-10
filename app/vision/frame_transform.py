"""Aspect-ratio-aware preprocessing for models trained on landscape court frames."""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class FrameTransform:
    source_width: int
    source_height: int
    rotated: bool
    scale_x: float
    scale_y: float
    pad_x: int = 0
    pad_y: int = 0


def to_landscape_model_frame(
    frame: np.ndarray,
    width: int,
    height: int,
    rotate_portrait: bool = False,
):
    """Fit a decoded frame into ``(width, height)`` without distorting aspect ratio.

    When ``rotate_portrait`` is True, portrait frames are rotated 90 degrees
    clockwise first to keep the ball larger in the resized canvas; keep it False
    for models that require upright court orientation (e.g. court keypoints).
    """
    source_height, source_width = frame.shape[:2]
    rotated = bool(rotate_portrait and source_height > source_width)
    image = cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE) if rotated else frame
    image_height, image_width = image.shape[:2]

    scale = min(width / image_width, height / image_height)
    resized_width = max(1, int(round(image_width * scale)))
    resized_height = max(1, int(round(image_height * scale)))
    resized = cv2.resize(image, (resized_width, resized_height))
    pad_x = (width - resized_width) // 2
    pad_y = (height - resized_height) // 2
    canvas = np.zeros((height, width, frame.shape[2]), dtype=frame.dtype)
    canvas[pad_y:pad_y + resized_height, pad_x:pad_x + resized_width] = resized
    return canvas, FrameTransform(source_width, source_height, rotated,
                                  resized_width / image_width, resized_height / image_height,
                                  pad_x, pad_y)


def model_point_to_source(x: float, y: float, transform: FrameTransform):
    """Map a point in model-input pixels back to the original decoded frame."""
    x = (x - transform.pad_x) / transform.scale_x
    y = (y - transform.pad_y) / transform.scale_y
    if transform.rotated:
        return y, transform.source_height - 1 - x
    return x, y
