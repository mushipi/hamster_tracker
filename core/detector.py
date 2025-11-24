from ultralytics import YOLO
import cv2
import numpy as np

class Detector:
    def __init__(self, model_path):
        print(f"Loading YOLO model from {model_path}...")
        self.model = YOLO(model_path)
        print("Model loaded.")

    def detect(self, frame):
        """
        Run detection on a frame.
        Returns a list of dicts: {'box': [x1, y1, x2, y2], 'conf': float, 'class': int, 'name': str}
        """
        results = self.model(frame, verbose=False)
        detections = []
        
        for r in results:
            boxes = r.boxes
            for box in boxes:
                b = box.xyxy[0].cpu().numpy().tolist() # [x1, y1, x2, y2]
                conf = float(box.conf[0])
                cls = int(box.cls[0])
                name = self.model.names[cls]
                
                detections.append({
                    'box': b,
                    'conf': conf,
                    'class': cls,
                    'name': name
                })
        
        return detections
