"""
activity_engine.py – Smart Activity & Object Detection Engine

Combines:
  1. YOLOv8 nano  → detects 80 COCO objects (cup, cell phone, laptop, person, etc.)
  2. CLIP ViT-B/32 → encodes each frame into a 512-dim semantic vector for natural-language search
  3. Zone logic    → maps (x,y) centroids to named office zones

Usage: imported by worker.py
"""

import logging
import time
from pathlib import Path
from typing import Optional
import cv2
import numpy as np

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lazy singletons – loaded once
# ---------------------------------------------------------------------------
_yolo_model = None
_clip_model = None

# Objects we care about for the activity summary
INTERESTING_OBJECTS = {
    "cup", "bottle", "wine glass", "fork", "knife", "spoon", "bowl",
    "cell phone", "laptop", "keyboard", "mouse", "book", "scissors",
    "remote", "tv", "monitor", "chair", "couch", "potted plant",
    "backpack", "handbag", "tie", "umbrella",
}

# ---------------------------------------------------------------------------
# Default zone map  (polygon corners as fraction of frame width/height)
# Customise in .env or via admin dashboard later
# ---------------------------------------------------------------------------
DEFAULT_ZONES = [
    {"name": "Entrance",      "x1": 0.00, "y1": 0.00, "x2": 0.25, "y2": 1.00},
    {"name": "Desk Area",     "x1": 0.25, "y1": 0.00, "x2": 0.65, "y2": 0.60},
    {"name": "Seating Area",  "x1": 0.25, "y1": 0.60, "x2": 0.65, "y2": 1.00},
    {"name": "Back Area",     "x1": 0.65, "y1": 0.00, "x2": 1.00, "y2": 1.00},
]


def _load_yolo():
    global _yolo_model
    if _yolo_model is None:
        from ultralytics import YOLO
        log.info("Loading YOLOv8n model…")
        # Use absolute path relative to project root
        model_path = Path(__file__).resolve().parents[1] / "models" / "yolov8n.pt"
        if not model_path.exists():
            # Fallback: download to models/ dir
            model_path.parent.mkdir(parents=True, exist_ok=True)
            _yolo_model = YOLO("yolov8n.pt")
            # Move to models dir if downloaded locally
            local = Path("yolov8n.pt")
            if local.exists():
                local.rename(model_path)
            _yolo_model = YOLO(str(model_path))
        else:
            _yolo_model = YOLO(str(model_path))
        log.info("YOLOv8n ready.")
    return _yolo_model


def _load_clip():
    global _clip_model
    if _clip_model is None:
        import warnings, os
        os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from sentence_transformers import SentenceTransformer
        log.info("Loading CLIP ViT-B/32…")
        _clip_model = SentenceTransformer("clip-ViT-B-32")
        log.info("CLIP ready.")
    return _clip_model


# ---------------------------------------------------------------------------
# Zone detection
# ---------------------------------------------------------------------------
def get_zone(cx_frac: float, cy_frac: float, zones=None) -> str:
    """Return the zone name for a normalised centroid (0–1 range)."""
    zones = zones or DEFAULT_ZONES
    for z in zones:
        if z["x1"] <= cx_frac <= z["x2"] and z["y1"] <= cy_frac <= z["y2"]:
            return z["name"]
    return "General Area"


# ---------------------------------------------------------------------------
# Main analysis function
# ---------------------------------------------------------------------------
def analyse_frame(
    frame: np.ndarray,
    camera_id: str,
    face_matches: list,          # list of dicts: {emp_id, emp_code, full_name, bbox, sim}
    snapshot_dir: Path,
    conf_threshold: float = 0.35,
) -> list[dict]:
    """
    Run YOLOv8 + CLIP on a frame.

    Returns a list of activity event dicts – one per detected *person*:
    {
        camera_id, employee_id, detected_name, activity_label,
        objects_detected, zone_name, confidence,
        frame_embedding (np.array 512), snapshot_path
    }
    """
    h, w = frame.shape[:2]
    yolo = _load_yolo()
    clip = _load_clip()

    # --- Run YOLO detection ---
    results = yolo(frame, verbose=False, conf=conf_threshold)[0]

    # Map class_id → label for all detections
    all_boxes = []  # {label, bbox_xyxy, conf}
    for box in results.boxes:
        cls_id = int(box.cls[0])
        label = yolo.names[cls_id]
        x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
        all_boxes.append({
            "label": label,
            "bbox": (x1, y1, x2, y2),
            "conf": float(box.conf[0]),
        })

    # Separate persons from objects
    person_boxes = [b for b in all_boxes if b["label"] == "person"]
    object_boxes = [b for b in all_boxes if b["label"] in INTERESTING_OBJECTS]

    if not person_boxes:
        return []

    # --- Compute CLIP embedding for the whole frame ---
    from PIL import Image as PILImage
    rgb = frame[:, :, ::-1]   # BGR→RGB
    pil_img = PILImage.fromarray(rgb.astype(np.uint8))
    frame_embedding = clip.encode(pil_img, show_progress_bar=False).astype(np.float32)
    norm = np.linalg.norm(frame_embedding)
    if norm > 0:
        frame_embedding = frame_embedding / norm

    events = []
    for pidx, person in enumerate(person_boxes):
        px1, py1, px2, py2 = person["bbox"]
        pcx = ((px1 + px2) / 2) / w
        pcy = ((py1 + py2) / 2) / h

        # Zone
        zone = get_zone(pcx, pcy)

        # --- Match person box to a known face (from InsightFace matches) ---
        emp_id = None
        detected_name = "Unknown"
        matched_conf = 0.0

        for face in face_matches:
            fx1, fy1, fx2, fy2 = face["bbox"]
            # Simple IoU-inspired check: face centre inside person box
            fcx = (fx1 + fx2) / 2
            fcy = (fy1 + fy2) / 2
            if px1 <= fcx <= px2 and py1 <= fcy <= py2 and face["sim"] > 0.45:
                emp_id = face["emp_id"]
                detected_name = face.get("full_name", face.get("emp_code", "Unknown"))
                matched_conf = face["sim"]
                break

        # --- Find objects near this person ---
        nearby_objects = []
        for obj in object_boxes:
            ox1, oy1, ox2, oy2 = obj["bbox"]
            ocx = (ox1 + ox2) / 2
            ocy = (oy1 + oy2) / 2
            # Object is "near" the person if its centre is within 1.5× the person bbox
            epx1 = px1 - (px2 - px1) * 0.25
            epx2 = px2 + (px2 - px1) * 0.25
            epy1 = py1 - (py2 - py1) * 0.25
            epy2 = py2 + (py2 - py1) * 0.25
            if epx1 <= ocx <= epx2 and epy1 <= ocy <= epy2:
                raw_label = obj["label"]
                # Normalize friendly names
                friendly_label = "phone" if raw_label == "cell phone" else raw_label
                nearby_objects.append(friendly_label)
                if raw_label != friendly_label:
                    nearby_objects.append(raw_label)

        # --- Build activity label ---
        unique_objs = sorted(list(set(nearby_objects)))
        display_objs = [o for o in unique_objs if o != "cell phone"] or unique_objs
        if display_objs:
            obj_str = ", ".join(display_objs)
            activity_label = f"holding {obj_str}" if len(display_objs) == 1 else f"with {obj_str}"
        else:
            # Infer posture from bbox aspect ratio
            height = py2 - py1
            width_ = px2 - px1
            ratio = height / max(width_, 1)
            if ratio > 1.8:
                activity_label = "standing"
            else:
                activity_label = "sitting"

        # --- Compute focused CLIP embedding for this person & interaction area ---
        pad_x = int((px2 - px1) * 0.15)
        pad_y = int((py2 - py1) * 0.15)
        cpx1 = max(0, px1 - pad_x)
        cpy1 = max(0, py1 - pad_y)
        cpx2 = min(w, px2 + pad_x)
        cpy2 = min(h, py2 + pad_y)
        person_crop = frame[cpy1:cpy2, cpx1:cpx2]

        if person_crop.size > 0:
            crop_rgb = person_crop[:, :, ::-1]
            pil_crop = PILImage.fromarray(crop_rgb.astype(np.uint8))
            person_embedding = clip.encode(pil_crop, show_progress_bar=False).astype(np.float32)
            p_norm = np.linalg.norm(person_embedding)
            if p_norm > 0:
                person_embedding = person_embedding / p_norm
        else:
            person_embedding = frame_embedding

        # Annotate the frame
        color = (0, 200, 100) if emp_id else (200, 100, 0)
        cv2.rectangle(frame, (px1, py1), (px2, py2), color, 2)
        label_txt = f"{detected_name} | {zone}"
        if nearby_objects:
            label_txt += f" | {', '.join(set(nearby_objects))}"
        cv2.putText(frame, label_txt, (px1, max(py1 - 8, 10)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

        # Save snapshot
        ts = int(time.time() * 1000)
        snap_name = f"act_{camera_id}_{ts}_{pidx}.jpg"
        snap_path = snapshot_dir / snap_name
        cv2.imwrite(str(snap_path), frame[py1:py2, px1:px2])

        events.append({
            "camera_id":        camera_id,
            "employee_id":      emp_id,
            "detected_name":    detected_name,
            "activity_label":   activity_label,
            "objects_detected": unique_objs,
            "zone_name":        zone,
            "confidence":       float(matched_conf or person["conf"]),
            "frame_embedding":  person_embedding,
            "snapshot_path":    str(snap_path),
        })

    return events
