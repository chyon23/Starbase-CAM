import cv2, os, threading, time, logging

class VideoStream:
    """Thread‑safe video capture that continuously reads frames.

    *source* may be an integer webcam index or a string URL (e.g., rtsp://).
    On Windows, integer sources use cv2.CAP_DSHOW to avoid Media Foundation stalls.
    """

    def __init__(self, source):
        # Accept integer index or string URL
        self.source = int(source) if str(source).isdigit() else source
        self.cap = None
        self.latest_frame = None
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._reader, daemon=True)
        self._open_capture()
        self.thread.start()

    def _open_capture(self):
        if isinstance(self.source, int):
            # Windows webcam via DirectShow (CAP_DSHOW)
            self.cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW)
        else:
            # Network stream (RTSP/HTTP)
            self.cap = cv2.VideoCapture(self.source)
        if not self.cap.isOpened():
            logging.error(f"Failed to open video source {self.source}")
        else:
            logging.info(f"Video source {self.source} opened")

    def _reader(self):
        backoff = 1.0  # seconds, exponential up to 10s
        while not self.stop_event.is_set():
            if not self.cap or not self.cap.isOpened():
                logging.warning("Capture lost – attempting reconnection")
                self._open_capture()
                time.sleep(backoff)
                backoff = min(backoff * 2, 10)
                continue
            ret, frame = self.cap.read()
            if not ret:
                logging.debug("Frame read failed – retrying with backoff")
                time.sleep(backoff)
                backoff = min(backoff * 2, 10)
                continue
            # Successful read – reset backoff
            backoff = 1.0
            with self.lock:
                self.latest_frame = frame
        # Cleanup on stop
        if self.cap:
            self.cap.release()
        logging.info("VideoStream stopped")

    def read(self):
        """Return the most recent frame (copy) or None if unavailable."""
        with self.lock:
            return self.latest_frame.copy() if self.latest_frame is not None else None

    def stop(self):
        self.stop_event.set()
        self.thread.join()
