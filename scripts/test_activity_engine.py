"""
Standalone test of activity_engine.py with a static image.
Run from: d:\Starbase CAM\vision-worker\
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import cv2
import numpy as np
from pathlib import Path

# Try to load a sample frame from enrolled photos
photo_path = Path(r"d:\Starbase CAM\data\enrolled_photos\EMP01")
photos = list(photo_path.glob("*.jpg")) if photo_path.exists() else []

if photos:
    frame = cv2.imread(str(photos[0]))
    print(f"Test frame loaded: {frame.shape} from {photos[0].name}")
else:
    # Create a dummy grey frame
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    frame[:] = (60, 60, 60)
    print("Using dummy grey frame (no enrolled photos found)")

# Test activity engine
try:
    from activity_engine import analyse_frame
    snap_dir = Path(r"d:\Starbase CAM\data\flagged_captures")
    snap_dir.mkdir(parents=True, exist_ok=True)

    face_matches = []  # no live face matches for this test

    print("\nRunning analyse_frame() ...")
    events = analyse_frame(frame, "test_cam", face_matches, snap_dir)
    print(f"analyse_frame() returned {len(events)} event(s)")
    for e in events:
        print(f"  → {e['detected_name']} | {e['activity_label']} | zone={e['zone_name']}")
        print(f"     embedding shape: {e['frame_embedding'].shape}")
        print(f"     snapshot: {e['snapshot_path']}")
    print("\n✅ activity_engine test PASSED")
except Exception as ex:
    import traceback
    print("\n❌ activity_engine test FAILED:")
    traceback.print_exc()
