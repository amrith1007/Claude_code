"""Person mask with MediaPipe's selfie-multiclass segmenter (same settings as v11)."""
import numpy as np
from . import config

_seg = None


def segmenter():
    global _seg
    if _seg is None:
        import mediapipe as mp  # noqa: F401  (import here: slow, and only needed for video stages)
        from mediapipe.tasks.python import vision, BaseOptions
        _seg = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
            base_options=BaseOptions(model_asset_path=config.SEG_MODEL),
            running_mode=vision.RunningMode.IMAGE, output_confidence_masks=True))
    return _seg


def person_mask(rgb):
    """rgb: HxWx3 uint8 -> HxW float32 person mask in 0..1 (soft edge, v11 thresholds)."""
    import mediapipe as mp
    r = segmenter().segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
    m = 1.0 - np.squeeze(r.confidence_masks[0].numpy_view()).astype(np.float32)
    return np.clip((m - 0.35) / 0.3, 0, 1)


class Smoother:
    """Temporal smoothing of masks, as in v11 (0.55 new + 0.45 previous)."""
    def __init__(self):
        self.prev = None

    def __call__(self, m):
        self.prev = m if self.prev is None else 0.55 * m + 0.45 * self.prev
        return self.prev.copy()
