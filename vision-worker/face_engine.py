# c:\Games\Starbase CAM\vision-worker\face_engine.py
import logging
import numpy as np
from insightface.app import FaceAnalysis
from config import INFERENCE_DEVICE

def _load_engine():
    """Initialise InsightFace FaceAnalysis according to INFERENCE_DEVICE."""
    if INFERENCE_DEVICE == "cuda":
        model_name = "buffalo_l"
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        ctx_id = 0
        det_size = (640, 640)
    else:  # default to CPU
        model_name = "buffalo_sc"
        providers = ["CPUExecutionProvider"]
        ctx_id = -1
        det_size = (320, 320)
    logging.info(f"Loading InsightFace model {model_name} on {INFERENCE_DEVICE}")
    app = FaceAnalysis(name=model_name, providers=providers, ctx_id=ctx_id, det_size=det_size)
    app.prepare(ctx_id=ctx_id)
    return app

# Singleton instance for the process
face_app = _load_engine()

def detect_and_embed(frame):
    """Detect faces in a BGR ``frame`` and return list of dicts with bbox, score, and L2‑normed 512‑dim embedding."""
    rgb = frame[:, :, ::-1]  # convert BGR to RGB for InsightFace
    faces = face_app.get(rgb)
    results = []
    for f in faces:
        emb = f.embedding.astype(np.float32)
        norm = np.linalg.norm(emb)
        if norm > 0:
            emb = emb / norm
        results.append({
            "bbox": f.bbox.astype(int).tolist(),
            "det_score": float(f.det_score),
            "embedding": emb,
        })
    return results

