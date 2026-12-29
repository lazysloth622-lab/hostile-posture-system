import cv2
import os
import threading
import queue
import time
import logging
from typing import Optional

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class AsyncVideoCapture:
    def __init__(self, source: str = "standby", queue_size: int = int(os.getenv("INGEST_QUEUE", "4")), loop: bool = True):
        self.raw_source = source
        if str(source).lower() in ("standby", "none", "", "-1", "off"):
            self.source = "standby"
            self.cap = None
            self.is_file = False
            self.loop = False
            self.queue = queue.Queue(maxsize=1)
            self.stopped = True
            self.thread = threading.Thread(target=self._update, daemon=True)
            self.fps = 0.0
            return

        self.source = int(source) if str(source).isdigit() else source
        self.is_file = not str(source).isdigit()
        self.loop = loop and self.is_file   # files loop forever; never freeze the demo
        if not self.is_file and os.name == 'nt':
            self.cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW)
        else:
            self.cap = cv2.VideoCapture(self.source)
        if not self.is_file:
            try:
                self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            except Exception:
                pass
        self.queue = queue.Queue(maxsize=1)
        self.stopped = False
        self.thread = threading.Thread(target=self._update, daemon=True)
        self.fps = 0.0

    def start(self):
        if self.cap is not None and not self.stopped:
            self.thread.start()
        return self

    def _update(self):
        if self.cap is None or not self.cap.isOpened():
            self.stopped = True
            return

        video_fps = self.cap.get(cv2.CAP_PROP_FPS) or 25.0
        if video_fps < 1.0 or video_fps > 120.0:
            video_fps = 25.0
        frame_interval = 1.0 / video_fps

        start_time = time.time()
        frames_processed = 0
        while not self.stopped:
            loop_t0 = time.time()
            ret, frame = self.cap.read()
            if not ret:
                if self.loop:
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)  # restart demo clip forever
                    continue
                logger.warning("Frame read failed")
                self.stopped = True
                break

            frame = cv2.resize(frame, (640, 640))

            if self.is_file:
                # Video file playback: pace to real-time FPS and avoid dropping frames
                try:
                    self.queue.put(frame, timeout=0.5)
                except queue.Full:
                    pass
                elapsed = time.time() - loop_t0
                to_sleep = frame_interval - elapsed
                if to_sleep > 0.005:
                    time.sleep(to_sleep)
            else:
                # Live webcam: keep only freshest frame to guarantee zero lag
                if self.queue.full():
                    try:
                        self.queue.get_nowait()
                    except queue.Empty:
                        pass
                try:
                    self.queue.put_nowait(frame)
                except queue.Full:
                    pass

            frames_processed += 1
            if time.time() - start_time > 1:
                self.fps = frames_processed / (time.time() - start_time)
                frames_processed = 0
                start_time = time.time()

        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass

    def stop(self):
        self.stopped = True
        if self.thread.is_alive():
            self.thread.join(timeout=0.3)
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None

    def get_frame(self, drain: Optional[bool] = None):
        """Return the freshest frame for live camera, or sequential frame for video files."""
        try:
            frame = self.queue.get(timeout=1.0)
        except queue.Empty:
            return None
        should_drain = drain if drain is not None else (not self.is_file)
        if should_drain:
            while True:
                try:
                    frame = self.queue.get_nowait()
                except queue.Empty:
                    break
        return frame
