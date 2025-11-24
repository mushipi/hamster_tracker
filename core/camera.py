import cv2
import time
import threading
from config import STREAM_CONFIG

class Camera:
    def __init__(self):
        self.stream_url = STREAM_CONFIG['main']
        self.cap = None
        self.last_frame = None
        self.lock = threading.Lock()
        self.is_running = False
        self.reconnect_interval = 5

    def start(self):
        if self.is_running:
            return
        self.is_running = True
        self.thread = threading.Thread(target=self._capture_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.is_running = False
        if self.thread:
            self.thread.join(timeout=1.0)
        if self.cap:
            self.cap.release()

    def _capture_loop(self):
        while self.is_running:
            if self.cap is None or not self.cap.isOpened():
                print(f"Connecting to camera... {self.stream_url[:20]}...")
                self.cap = cv2.VideoCapture(self.stream_url)
                if not self.cap.isOpened():
                    print("Connection failed. Retrying...")
                    time.sleep(self.reconnect_interval)
                    continue
                print("Camera connected.")

            ret, frame = self.cap.read()
            if not ret:
                print("Frame read failed. Reconnecting...")
                self.cap.release()
                self.cap = None
                time.sleep(1)
                continue

            with self.lock:
                self.last_frame = frame

            # Limit FPS slightly to save CPU if needed, though read() blocks usually
            # time.sleep(0.01) 

    def get_frame(self):
        with self.lock:
            if self.last_frame is not None:
                return self.last_frame.copy()
            return None
