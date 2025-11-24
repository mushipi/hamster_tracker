import json
import os
import cv2
import numpy as np

class ZoneManager:
    def __init__(self, config_file='data/zones.json'):
        self.config_file = config_file
        self.mask_points = [] # List of [x, y]
        self.zones = [] # List of {'name': str, 'type': str, 'points': [[x,y]...], 'settings': {}}
        self.load_config()

    def load_config(self):
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    data = json.load(f)
                    self.mask_points = data.get('mask', [])
                    self.zones = data.get('zones', [])
            except Exception as e:
                print(f"Error loading zones: {e}")

    def save_mask(self, points):
        """
        points: list of [x, y] lists.
        """
        self.mask_points = points
        self.save_config()

    def save_zones(self, zones):
        """
        zones: list of zone dicts
        """
        self.zones = zones
        self.save_config()

    def save_config(self):
        try:
            with open(self.config_file, 'w') as f:
                json.dump({
                    'mask': self.mask_points,
                    'zones': self.zones
                }, f, indent=2)
        except Exception as e:
            print(f"Error saving zones: {e}")

    def is_inside_mask(self, point):
        """
        Check if a point (x, y) is inside the mask polygon.
        Returns True if inside (should be ignored).
        """
        if len(self.mask_points) < 3:
            return False

        pts = np.array(self.mask_points, dtype=np.int32)
        # pointPolygonTest returns positive if inside, negative if outside, 0 on edge
        dist = cv2.pointPolygonTest(pts, point, False)
        return dist >= 0

    def get_zone_at(self, point):
        """
        Returns the zone dict if point is inside a zone, else None.
        Prioritizes zones based on order in list (first match).
        """
        for zone in self.zones:
            points = zone.get('points', [])
            if len(points) < 3:
                continue
            
            pts = np.array(points, dtype=np.int32)
            dist = cv2.pointPolygonTest(pts, point, False)
            if dist >= 0:
                return zone
        return None
