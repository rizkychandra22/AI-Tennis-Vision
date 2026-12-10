"""Compatibility facade for the shared analysis engine.

New application code should construct ``AnalysisEngine`` through a service
adapter. This class preserves the old import and call shape for integrations.
"""

from typing import List, Optional, Tuple

import numpy as np

from app.services.analysis.engine import AnalysisEngine


class VisionPipeline(AnalysisEngine):
    def __init__(self, fps: float = 30.0,
                 custom_corners: Optional[List[Tuple[float, float]]] = None):
        super().__init__(fps=fps)
        if custom_corners and len(custom_corners) == 4:
            self.set_calibration(custom_corners)

    def process_frame(self, frame: np.ndarray, frame_idx: int, timestamp: float):
        return super().process_frame(frame, frame_idx, timestamp)
