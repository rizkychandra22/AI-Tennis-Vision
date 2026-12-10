"""Vision component exports, loaded lazily where they depend on services."""

__all__ = [
    "CourtModel", "BallDetector", "BallTracker", "BounceDetector",
    "SpeedEstimator", "InOutClassifier", "VisionPipeline",
]


def __getattr__(name):
    modules = {
        "CourtModel": "court",
        "BallDetector": "ball_detector",
        "BallTracker": "ball_tracker",
        "BounceDetector": "bounce_detector",
        "SpeedEstimator": "speed_estimator",
        "InOutClassifier": "in_out_classifier",
        "VisionPipeline": "pipeline",
    }
    module_name = modules.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = __import__(f"app.vision.{module_name}", fromlist=[name])
    return getattr(module, name)
