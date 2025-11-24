import cv2
import numpy as np
import json
import os

class PerspectiveTransformer:
    def __init__(self, config_file='data/calibration.json'):
        self.config_file = config_file
        self.src_points = []
        self.real_width = 600 # Default mm
        self.real_height = 400 # Default mm
        self.matrix = None
        self.target_size = (600, 400)
        self.load_config()

    def load_config(self):
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    data = json.load(f)
                    self.src_points = data.get('points', [])
                    self.real_width = data.get('width_mm', 600)
                    self.real_height = data.get('height_mm', 400)
                    
                    if len(self.src_points) == 4:
                        self.update_matrix()
            except Exception as e:
                print(f"Error loading calibration: {e}")
        
        # Default to empty if failed or not found
        if len(self.src_points) != 4:
            self.src_points = []
            self.matrix = None

    def save_config(self, points, width_mm, height_mm):
        """
        points: list of [x, y] lists. Order: Top-Left, Top-Right, Bottom-Right, Bottom-Left
        width_mm: real world width in mm
        height_mm: real world height in mm
        """
        if len(points) != 4:
            raise ValueError("Must provide exactly 4 points")
        
        self.src_points = points
        self.real_width = int(width_mm)
        self.real_height = int(height_mm)
        self.update_matrix()
        
        try:
            with open(self.config_file, 'w') as f:
                json.dump({
                    'points': points,
                    'width_mm': self.real_width,
                    'height_mm': self.real_height
                }, f)
        except Exception as e:
            print(f"Error saving calibration: {e}")

    def order_points(self, pts):
        # Sort the points based on their x-coordinates
        xSorted = pts[np.argsort(pts[:, 0]), :]

        # Grab the left-most and right-most points from the sorted x-roodinate points
        leftMost = xSorted[:2, :]
        rightMost = xSorted[2:, :]

        # Now, sort the left-most coordinates according to their
        # y-coordinates so we can grab the top-left and bottom-left points
        leftMost = leftMost[np.argsort(leftMost[:, 1]), :]
        (tl, bl) = leftMost

        # Now that we have the top-left coordinate, use it as an anchor to
        # calculate the Euclidean distance between the top-left and right-most points;
        # by the Pythagorean theorem, the point with the largest distance will be
        # our bottom-right point
        D = np.linalg.norm(rightMost - tl, axis=1)
        (br, tr) = rightMost[np.argsort(D)[::-1], :]

        return np.array([tl, tr, br, bl], dtype="float32")

    def update_matrix(self):
        if len(self.src_points) != 4:
            return

        # Set target size based on real dimensions (1px = 1mm)
        self.target_size = (self.real_width, self.real_height)

        pts1 = np.array(self.src_points, dtype="float32")
        # Automatically order points to TL, TR, BR, BL
        pts1 = self.order_points(pts1)
        
        # Target coordinates: (0,0), (w,0), (w,h), (0,h)
        w, h = self.target_size
        pts2 = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
        
        self.matrix = cv2.getPerspectiveTransform(pts1, pts2)

    def warp_image(self, frame):
        if self.matrix is None:
            return frame # Return original if not calibrated
            
        w, h = self.target_size
        return cv2.warpPerspective(frame, self.matrix, (w, h))

    def transform_point(self, x, y):
        """Transform a single point from source to target coordinates"""
        if self.matrix is None:
            return (x, y)

        # PerspectiveTransform expects a list of points
        pts = np.float32([[[x, y]]])
        transformed = cv2.perspectiveTransform(pts, self.matrix)
        return tuple(transformed[0][0])
