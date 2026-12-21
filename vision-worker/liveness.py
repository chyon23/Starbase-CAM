"""
liveness.py – passive face anti-spoofing (photo / phone-screen replay detection).

Model: models/antispoof_minifas_int8.onnx
  from github.com/facenox/face-antispoof-onnx (Apache-2.0), MiniFASNet-based, INT8.
  Input  (N, 3, 128, 128) float32 RGB / 255
  Output (N, 2) raw logits: [real, spoof]
Preprocessing mirrors the upstream src/inference/preprocess.py.
"""
import logging
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

from config import LIVENESS_THRESHOLD

MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "antispoof_minifas_int8.onnx"
INPUT_SIZE = 128
BBOX_EXPANSION = 1.5  # upstream default: model was trained on face + surrounding context

_session = ort.InferenceSession(str(MODEL_PATH), providers=["CPUExecutionProvider"])
_input_name = _session.get_inputs()[0].name
# Threshold is configured as a probability; the model compares logit differences.
_logit_threshold = float(np.log(LIVENESS_THRESHOLD / (1 - LIVENESS_THRESHOLD)))
logging.info(f"Liveness model loaded ({MODEL_PATH.name}), threshold p={LIVENESS_THRESHOLD}")


def _crop(frame_bgr, bbox):
    """Square crop around the bbox centre, side = max(w, h) * 1.5, reflect-padded at edges."""
    x1, y1, x2, y2 = bbox
    side = int(max(x2 - x1, y2 - y1) * BBOX_EXPANSION)
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    left, top = cx - side // 2, cy - side // 2
    h, w = frame_bgr.shape[:2]
    pad = max(0, -left, -top, left + side - w, top + side - h)
    if pad:
        frame_bgr = cv2.copyMakeBorder(frame_bgr, pad, pad, pad, pad, cv2.BORDER_REFLECT_101)
        left, top = left + pad, top + pad
    return frame_bgr[top:top + side, left:left + side]


def _preprocess(crop_bgr):
    rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
    interp = cv2.INTER_LANCZOS4 if rgb.shape[0] < INPUT_SIZE else cv2.INTER_AREA
    rgb = cv2.resize(rgb, (INPUT_SIZE, INPUT_SIZE), interpolation=interp)
    return rgb.transpose(2, 0, 1).astype(np.float32) / 255.0


def check_liveness(frame_bgr, bbox):
    """Return (is_real, real_probability) for one face bbox (x1, y1, x2, y2) in a BGR frame."""
    crop = _crop(frame_bgr, bbox)
    if crop.size == 0:
        return False, 0.0
    logits = _session.run(None, {_input_name: _preprocess(crop)[None]})[0][0]
    diff = float(logits[0] - logits[1])
    return diff >= _logit_threshold, float(1 / (1 + np.exp(-diff)))


if __name__ == "__main__":
    # Self-check: python liveness.py  (shape/edge handling only, not accuracy)
    frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    assert _crop(frame, (100, 100, 200, 220)).shape == (180, 180, 3)
    assert _crop(frame, (0, 0, 60, 60)).shape == (90, 90, 3)          # top-left edge → padded
    assert _crop(frame, (600, 440, 640, 480)).shape == (60, 60, 3)    # bottom-right edge
    real, p = check_liveness(frame, (200, 150, 320, 290))
    assert isinstance(real, bool) and 0.0 <= p <= 1.0
    print("liveness self-check OK", real, round(p, 3))
