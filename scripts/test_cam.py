import cv2

cap = cv2.VideoCapture(0)
if not cap.isOpened():
    print("CAM_ERROR: Cannot open camera 0")
else:
    ret, frame = cap.read()
    if ret:
        print(f"CAM_OK: frame read successfully shape={frame.shape}")
    else:
        print("CAM_ERROR: Camera opened but could not read frame")
    cap.release()
