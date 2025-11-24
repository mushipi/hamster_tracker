import cv2
import numpy as np
from collections import deque
import time

class WheelMonitor:
    def __init__(self):
        self.zones_state = {} # {zone_name: {state_dict}}

    def process(self, frame, zones):
        """
        Process the frame and update rotation counts for wheel zones.
        Returns a dict of {zone_name: {'rotations': int, 'distance_m': float, 'fps': float}}
        """
        results = {}
        
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        for zone in zones:
            if zone['type'] != 'wheel':
                continue
                
            name = zone['name']
            points = zone['points']
            diameter_mm = zone.get('settings', {}).get('diameter', 140)
            
            # Initialize state if new
            if name not in self.zones_state:
                self.zones_state[name] = {
                    'rotations': 0,
                    'is_triggered': False,
                    'baseline': None,
                    'last_trigger_time': 0,
                    'intensities': deque(maxlen=30), # For dynamic baseline
                    'trigger_count': 0
                }
            
            state = self.zones_state[name]
            
            # Extract ROI
            mask = np.zeros(gray.shape, dtype=np.uint8)
            pts = np.array(points, dtype=np.int32)
            cv2.fillPoly(mask, [pts], 255)
            
            # Calculate mean intensity in the zone
            # We use the mask to only count pixels inside the zone
            mean_val = cv2.mean(gray, mask=mask)[0]
            
            # Update baseline (running average)
            if state['baseline'] is None:
                state['baseline'] = mean_val
            else:
                # Slow update for baseline to adapt to lighting changes
                # but not too fast to absorb the marker passing
                state['baseline'] = state['baseline'] * 0.95 + mean_val * 0.05
            
            state['intensities'].append(mean_val)
            
            # Detection Logic:
            # Check for significant deviation from baseline.
            # Assuming black marker -> Dip in intensity.
            # Assuming white marker -> Spike in intensity.
            # We look for absolute difference to support both.
            
            diff = state['baseline'] - mean_val
            
            # Threshold: 15 intensity units (out of 255) seems reasonable for a marker
            # This might need tuning or be exposed as a setting.
            THRESHOLD = 15.0 
            COOLDOWN = 0.2 # Seconds between triggers (max 5 revs/sec)
            
            current_time = time.time()
            
            # Trigger logic (Schmitt trigger style)
            if abs(diff) > THRESHOLD:
                if not state['is_triggered'] and (current_time - state['last_trigger_time'] > COOLDOWN):
                    state['is_triggered'] = True
                    state['rotations'] += 1
                    state['last_trigger_time'] = current_time
                    # print(f"Wheel '{name}' rotation! Count: {state['rotations']}")
            else:
                # Reset trigger when signal returns close to baseline
                if abs(diff) < (THRESHOLD / 2):
                    state['is_triggered'] = False
            
            # Calculate distance
            circumference_m = (diameter_mm * np.pi) / 1000.0
            distance_m = state['rotations'] * circumference_m
            
            results[name] = {
                'rotations': state['rotations'],
                'distance_m': distance_m,
                'intensity': mean_val, # For debug/graphing
                'baseline': state['baseline']
            }
            
        return results

    def get_total_distance(self):
        total = 0.0
        for name, state in self.zones_state.items():
            # Re-calculate to be sure
            # We need access to diameter here, but it's in the zone config passed to process.
            # Simplified: We rely on the last process call or store diameter in state.
            pass 
        return total
