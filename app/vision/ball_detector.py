import os
import cv2
import numpy as np
from typing import Optional, Tuple
from app.core.config import settings


class BallDetector:
    """Dedicated Tennis Ball Detector.
    Supports YOLO (COCO class 32 'sports ball' or fine-tuned weights) with a
    conservative HSV contour fallback for rapid, motion-blurred tennis balls.
    """

    def __init__(
        self,
        model_path: Optional[str] = None,
        conf_threshold: float = settings.BALL_CONF_THRESHOLD
    ):
        # Preserve operator tuning while preventing very low confidence values
        # from making generic COCO ``sports ball`` detections overly permissive.
        self.conf_threshold = max(conf_threshold, 0.35)
        self.model = None

        # Resolve model path (check models/ folder or default model name)
        target_model = model_path or os.path.join(settings.MODELS_DIR, settings.YOLO_MODEL_NAME)
        if not os.path.exists(target_model):
            target_model = settings.YOLO_MODEL_NAME

        try:
            from ultralytics import YOLO
            self.model = YOLO(target_model)
        except Exception as e:
            print(f"[BallDetector] YOLO not available ({e}). Fallback detector active.")

    def detect(self, frame: np.ndarray) -> Optional[Tuple[float, float, float]]:
        """Detects tennis ball in a single BGR frame.
        Returns: (center_x, center_y, confidence) or None.
        """
        # 1. Primary: YOLO model inference
        if self.model is not None:
            try:
                results = self.model.predict(
                    source=frame,
                    classes=[32],  # sports ball
                    conf=self.conf_threshold,
                    verbose=False
                )
                if len(results) > 0 and len(results[0].boxes) > 0:
                    boxes = results[0].boxes
                    frame_area = frame.shape[0] * frame.shape[1]
                    for best_idx in boxes.conf.argsort(descending=True).tolist():
                        box = boxes.xyxy[best_idx].cpu().numpy()
                        width = float(box[2] - box[0])
                        height = float(box[3] - box[1])
                        box_area = width * height
                        aspect_ratio = width / height if height > 0 else 0
                        # A tennis ball should occupy a compact, near-square region.
                        # Reject large ``sports ball`` detections that are more likely
                        # to be a person or another foreground object in webcam use.
                        if box_area > frame_area * 0.015 or not 0.55 <= aspect_ratio <= 1.8:
                            continue
                        conf = float(boxes.conf[best_idx].cpu().numpy())
                        cx = float((box[0] + box[2]) / 2.0)
                        cy = float((box[1] + box[3]) / 2.0)
                        return cx, cy, conf
            except Exception:
                pass

        # 2. Secondary Fallback: only accept a compact, saturated, round candidate.
        # A broad HSV mask alone can mistake warm skin or court objects for a ball.
        return self._color_detect(frame)

    def _color_detect(self, frame: np.ndarray) -> Optional[Tuple[float, float, float]]:
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        lower_yellow = np.array([28, 110, 90])
        upper_yellow = np.array([65, 255, 255])
        mask = cv2.inRange(hsv, lower_yellow, upper_yellow)

        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        frame_area = frame.shape[0] * frame.shape[1]
        min_area = max(8.0, frame_area * 0.000005)
        max_area = max(80.0, frame_area * 0.001)
        candidates = []
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if not min_area <= area <= max_area:
                continue

            x, y, width, height = cv2.boundingRect(cnt)
            if width == 0 or height == 0:
                continue
            aspect_ratio = width / height
            if not 0.72 <= aspect_ratio <= 1.38:
                continue

            ((cx, cy), radius) = cv2.minEnclosingCircle(cnt)
            circularity = area / (np.pi * (radius ** 2)) if radius > 0 else 0
            rectangular_fill = area / (width * height)
            if circularity < 0.72 or rectangular_fill < 0.55:
                continue

            candidates.append((circularity * rectangular_fill, cx, cy))

        if candidates:
            confidence, cx, cy = max(candidates, key=lambda item: item[0])
            return float(cx), float(cy), float(min(0.75, 0.55 + confidence * 0.2))

        return None
