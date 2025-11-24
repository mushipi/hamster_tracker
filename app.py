import cv2
import threading
import time
import uvicorn
import numpy as np
from fastapi import FastAPI, Response, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel
from typing import List

from config import APP_CONFIG, MODEL_PATH
from core.camera import Camera
from core.transformer import PerspectiveTransformer
from core.detector import Detector

app = FastAPI()

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

from core.zones import ZoneManager
from core.wheel import WheelMonitor

# Global Objects
camera = Camera()
transformer = PerspectiveTransformer()
zone_manager = ZoneManager()
wheel_monitor = WheelMonitor()
detector = None 

from collections import deque

# Global State
class GridManager:
    def __init__(self, width_mm: float, height_mm: float, cell_size_mm: int = 5):
        self.cell_size_mm = cell_size_mm
        self.width_mm = width_mm
        self.height_mm = height_mm
        self.cols = int(width_mm / cell_size_mm)
        self.rows = int(height_mm / cell_size_mm)
        # 2D array: grid[row][col] = seconds (float)
        self.grid = [[0.0 for _ in range(self.cols)] for _ in range(self.rows)]
        # Tags: {(row, col): "tag_name"}
        self.tags = {}
        self.lock = threading.Lock()
        print(f"Grid initialized: {self.cols}x{self.rows} cells ({cell_size_mm}mm each)")

    def update_dimensions(self, width_mm: float, height_mm: float):
        with self.lock:
            if self.width_mm == width_mm and self.height_mm == height_mm:
                return # No change
            
            print(f"Resizing grid: {self.width_mm}x{self.height_mm} -> {width_mm}x{height_mm}")
            self.width_mm = width_mm
            self.height_mm = height_mm
            self.cols = int(width_mm / self.cell_size_mm)
            self.rows = int(height_mm / self.cell_size_mm)
            # Reset grid on resize (simplest approach for now)
            self.grid = [[0.0 for _ in range(self.cols)] for _ in range(self.rows)]
            self.tags = {} # Reset tags too as indices change

    def add_duration(self, x_mm: float, y_mm: float, duration_sec: float):
        with self.lock:
            col = int(x_mm / self.cell_size_mm)
            row = int(y_mm / self.cell_size_mm)

            if 0 <= col < self.cols and 0 <= row < self.rows:
                self.grid[row][col] += duration_sec

    def set_tags(self, cells: List[List[int]], tag_name: str):
        with self.lock:
            for r, c in cells:
                if 0 <= r < self.rows and 0 <= c < self.cols:
                    if tag_name:
                        self.tags[(r, c)] = tag_name
                    else:
                        # Clear tag if empty name
                        if (r, c) in self.tags:
                            del self.tags[(r, c)]

    def get_heatmap_data(self):
        with self.lock:
            # Convert tags dict to list for JSON serialization if needed, 
            # or just send the dict (keys need to be strings for JSON)
            # Let's send a sparse representation of tags
            tags_list = [{"r": r, "c": c, "tag": tag} for (r, c), tag in self.tags.items()]
            
            return {
                "rows": self.rows,
                "cols": self.cols,
                "cell_size_mm": self.cell_size_mm,
                "grid": self.grid,
                "tags": tags_list,
                "max_value": max([max(row) for row in self.grid]) if self.grid else 0
            }

    def get_tag_stats(self):
        with self.lock:
            stats = {}
            for r in range(self.rows):
                for c in range(self.cols):
                    tag = self.tags.get((r, c))
                    if tag:
                        if tag not in stats:
                            stats[tag] = 0.0
                        stats[tag] += self.grid[r][c]
            return stats

# Initialize Managers
zone_manager = ZoneManager()
# Default 600x400, will be updated by load_calibration
grid_manager = GridManager(600, 400) 

class GlobalState:
    def __init__(self):
        self.latest_processed_frame = None
        self.latest_raw_frame = None
        self.latest_warped_frame = None # Clean warped frame for UI
        self.lock = threading.Lock()
        self.detections = []
        self.max_detections = 1 # Default to 1 hamster
        self.min_confidence = 0.3 # Default min confidence
        self.total_distance = 0.0 # Total distance in mm (Walking)
        self.wheel_stats = {} # {zone_name: {rotations, distance_m}}
        self.last_position = None # (x, y) of the primary hamster
        self.position_history = deque(maxlen=15) # Increased smoothing window
        self.last_update_time = time.time() # For duration calculation

# ... (Previous imports)
from core.database import Database
from datetime import datetime

# ... (Global Objects)
db = Database()

# ... (Global State Class)
class GlobalState:
    def __init__(self):
        # ... (Existing init)
        self.latest_processed_frame = None
        self.latest_raw_frame = None
        self.latest_warped_frame = None 
        self.lock = threading.Lock()
        self.detections = []
        self.max_detections = 1 
        self.min_confidence = 0.3 
        self.total_distance = 0.0 
        self.wheel_stats = {} 
        self.last_position = None 
        self.position_history = deque(maxlen=15) 
        self.last_update_time = time.time() 
        
        # Persistence Tracking
        self.last_save_time = time.time()
        self.prev_stats = {
            "total_distance": 0.0,
            "wheel_distance": 0.0,
            "wheel_rotations": 0,
            "zone_durations": {} 
        }

state = GlobalState()

# ... (Load Data on Startup)
def load_daily_data():
    today = datetime.now().strftime("%Y-%m-%d")
    print(f"Loading data for {today}...")
    
    # Load Summary
    summary = db.load_daily_summary(today)
    if summary:
        with state.lock:
            state.total_distance = summary['total_distance_m'] * 1000.0 # Convert back to mm
            # Wheel stats are a bit complex to restore fully because they are per-zone in memory
            # For now, we just restore the aggregate if we had a way to map back.
            # Actually, wheel_stats in state is {zone_name: {rotations, distance_m}}
            # We only saved aggregate. Let's just trust the DB for aggregate reporting, 
            # but for runtime accumulation, we might start from 0 for "session" or try to restore.
            # Simpler: Just restore total_distance for now as it's the main metric.
            print(f"Restored total distance: {state.total_distance} mm")
            
            # Update prev_stats to match restored data so we don't double count
            state.prev_stats["total_distance"] = state.total_distance
            state.prev_stats["wheel_distance"] = summary['wheel_distance_m']
            state.prev_stats["wheel_rotations"] = summary['wheel_rotations']

    # Load Heatmap
    heatmap_data = db.load_heatmap(today)
    if heatmap_data:
        # We need to be careful if grid dimensions changed.
        # grid_manager.update_dimensions check should handle it if we pass same dims.
        # But here we want to restore the grid values.
        if heatmap_data.get('grid'):
            with grid_manager.lock:
                # Check if dimensions match
                if len(heatmap_data['grid']) == grid_manager.rows and len(heatmap_data['grid'][0]) == grid_manager.cols:
                    grid_manager.grid = heatmap_data['grid']
                    # Restore tags
                    if 'tags' in heatmap_data:
                        for t in heatmap_data['tags']:
                            grid_manager.tags[(t['r'], t['c'])] = t['tag']
                    print("Restored heatmap data.")
                else:
                    print("Stored heatmap dimensions mismatch, skipping restore.")

                    print("Stored heatmap dimensions mismatch, skipping restore.")
    
    # Load Settings
    max_det = db.load_setting("max_detections")
    if max_det:
        state.max_detections = int(max_det)
        
    min_conf = db.load_setting("min_confidence")
    if min_conf:
        state.min_confidence = float(min_conf)
    
    print(f"Loaded settings: Max Det={state.max_detections}, Min Conf={state.min_confidence}")

# Call load on startup
load_daily_data()

# ... (Processing Loop - Add Periodic Save)
def get_detector():
    global detector
    if detector is None:
        detector = Detector(MODEL_PATH)
    return detector

def processing_loop():
    camera.start()
    det = get_detector()
    
    while True:
        try:
            # ... (Existing processing logic) ...
            frame = camera.get_frame()
            if frame is None:
                time.sleep(0.1)
                continue

            # ... (Capture, Warp, Detect, Track logic) ...
            # (Keep existing logic for detection and distance calculation)
            
            # Store raw frame for calibration
            with state.lock:
                state.latest_raw_frame = frame.copy()

            # Warp image
            warped = transformer.warp_image(frame)
            
            # Store clean warped frame
            with state.lock:
                state.latest_warped_frame = warped.copy()
            
            # Detect
            detections = det.detect(warped)
            
            valid_detections = []
            min_conf = state.min_confidence
            
            for d in detections:
                box = d['box']
                conf = d['conf']
                if conf < min_conf: continue
                x1, y1, x2, y2 = map(int, box)
                center_x = int((x1 + x2) / 2)
                center_y = int((y1 + y2) / 2)
                if zone_manager.is_inside_mask((center_x, center_y)): continue
                valid_detections.append(d)

            valid_detections.sort(key=lambda x: x['conf'], reverse=True)
            with state.lock:
                max_det = state.max_detections
            if len(valid_detections) > max_det:
                valid_detections = valid_detections[:max_det]
            
            # Calculate activity
            current_pos = None
            wheel_results = wheel_monitor.process(warped, zone_manager.zones)
            in_wheel_zone = False
            
            if len(valid_detections) > 0:
                d = valid_detections[0]
                box = d['box']
                x1, y1, x2, y2 = map(int, box)
                cx = (x1 + x2) / 2
                cy = (y1 + y2) / 2
                
                current_time = time.time()
                dt = current_time - state.last_update_time
                state.last_update_time = current_time
                
                if dt > 1.0: dt = 0.033 

                h, w = warped.shape[:2]
                x_mm = (cx / w) * grid_manager.width_mm
                y_mm = (cy / h) * grid_manager.height_mm
                
                grid_manager.add_duration(x_mm, y_mm, dt)

                current_zone = zone_manager.get_zone_at((cx, cy))
                if current_zone:
                    if current_zone['type'] == 'wheel': in_wheel_zone = True
                    elif current_zone['type'] == 'nocount': in_wheel_zone = True

                state.position_history.append((cx, cy))
                avg_x = sum(p[0] for p in state.position_history) / len(state.position_history)
                avg_y = sum(p[1] for p in state.position_history) / len(state.position_history)
                current_pos = (avg_x, avg_y)

                with state.lock:
                    state.wheel_stats = wheel_results
                    if state.last_position is not None:
                        if not in_wheel_zone:
                            dist = np.sqrt((avg_x - state.last_position[0])**2 + (avg_y - state.last_position[1])**2)
                            if dist > 20.0:
                                state.total_distance += dist
                                state.last_position = current_pos
                        else:
                            state.last_position = current_pos
                    else:
                        state.last_position = current_pos

            # ... (Drawing logic) ...
            for d in valid_detections:
                 # ... (Draw box) ...
                 box = d['box']
                 x1, y1, x2, y2 = map(int, box)
                 cv2.rectangle(warped, (x1, y1), (x2, y2), (0, 255, 0), 2)
                 cv2.putText(warped, f"{d['name']} {d['conf']:.2f}", (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

            if len(zone_manager.mask_points) >= 3:
                pts = np.array(zone_manager.mask_points, dtype=np.int32)
                cv2.polylines(warped, [pts], True, (0, 0, 255), 2)

            for zone in zone_manager.zones:
                pts = np.array(zone['points'], dtype=np.int32)
                color = (0, 255, 255)
                if zone['type'] == 'wheel': color = (255, 0, 255)
                elif zone['type'] == 'food': color = (255, 255, 0)
                cv2.polylines(warped, [pts], True, color, 2)
                M = cv2.moments(pts)
                if M["m00"] != 0:
                    cX = int(M["m10"] / M["m00"])
                    cY = int(M["m01"] / M["m00"])
                    cv2.putText(warped, zone['name'], (cX - 20, cY), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
            
            with state.lock:
                state.latest_processed_frame = warped
                state.detections = valid_detections

            # --- Periodic Save Logic (Every 30s) ---
            current_time = time.time()
            if current_time - state.last_save_time >= 30.0:
                save_interval_data()
                state.last_save_time = current_time

        except Exception as e:
            print(f"Error in processing loop: {e}")
            import traceback
            traceback.print_exc()
            time.sleep(1)

        time.sleep(0.01)

def save_interval_data():
    try:
        now_str = datetime.now().isoformat()
        today_str = datetime.now().strftime("%Y-%m-%d")
        
        with state.lock:
            # Current Totals
            curr_total_dist = state.total_distance
            curr_wheel_dist_m = sum(s['distance_m'] for s in state.wheel_stats.values())
            curr_wheel_rots = sum(s['rotations'] for s in state.wheel_stats.values())
            
            # Calculate Deltas
            delta_dist_m = (curr_total_dist - state.prev_stats["total_distance"]) / 1000.0
            delta_wheel_m = curr_wheel_dist_m - state.prev_stats["wheel_distance"]
            delta_wheel_rots = curr_wheel_rots - state.prev_stats["wheel_rotations"]
            
            # Get Zone Stats (Snapshot for now, ideally delta too but simpler to just log current aggregate or diff)
            # Grid manager has the source of truth for zone durations via tags.
            curr_zone_stats = grid_manager.get_tag_stats()
            
            # Calculate Zone Deltas
            prev_zone_stats = state.prev_stats["zone_durations"]
            delta_zone_stats = {}
            for tag, duration in curr_zone_stats.items():
                prev_dur = prev_zone_stats.get(tag, 0.0)
                delta = duration - prev_dur
                if delta > 0:
                    delta_zone_stats[tag] = delta
            
            # Update Prev Stats
            state.prev_stats["total_distance"] = curr_total_dist
            state.prev_stats["wheel_distance"] = curr_wheel_dist_m
            state.prev_stats["wheel_rotations"] = curr_wheel_rots
            state.prev_stats["zone_durations"] = curr_zone_stats.copy()

        # Log Interval
        interval_stats = {
            "timestamp": now_str,
            "duration_sec": 30.0,
            "distance_m": delta_dist_m,
            "wheel_m": delta_wheel_m,
            "wheel_rotations": int(delta_wheel_rots),
            "zone_durations": delta_zone_stats
        }
        db.log_interval_stats(interval_stats)
        
        # Update Daily Summary
        daily_stats = {
            "total_distance_m": curr_total_dist / 1000.0,
            "wheel_distance_m": curr_wheel_dist_m,
            "wheel_rotations": int(curr_wheel_rots)
        }
        db.update_daily_summary(today_str, daily_stats)
        
        # Save Heatmap
        heatmap_data = grid_manager.get_heatmap_data()
        db.save_heatmap(today_str, heatmap_data)
        
        print(f"[{now_str}] Saved interval data. Dist: {delta_dist_m:.2f}m")
        
    except Exception as e:
        print(f"Error saving interval data: {e}")

# ... (Rest of app.py)

# Start background thread
thread = threading.Thread(target=processing_loop, daemon=True)
thread.start()

@app.get("/")
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

def generate_frames(mode='processed'):
    while True:
        with state.lock:
            if mode == 'raw':
                frame = state.latest_raw_frame
            elif mode == 'warped':
                frame = state.latest_warped_frame
            else:
                frame = state.latest_processed_frame
        
        if frame is None:
            time.sleep(0.1)
            continue
            
        ret, buffer = cv2.imencode('.jpg', frame)
        if not ret:
            continue
            
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        time.sleep(0.05) # Limit stream FPS

@app.get("/stream/video")
async def video_feed():
    return StreamingResponse(generate_frames('processed'), media_type="multipart/x-mixed-replace; boundary=frame")

@app.get("/stream/raw")
async def raw_feed():
    return StreamingResponse(generate_frames('raw'), media_type="multipart/x-mixed-replace; boundary=frame")

@app.get("/stream/warped")
async def warped_feed():
    return StreamingResponse(generate_frames('warped'), media_type="multipart/x-mixed-replace; boundary=frame")

class CalibrationData(BaseModel):
    points: List[List[float]]
    width_mm: float
    height_mm: float

@app.post("/api/calibrate")
async def calibrate(data: CalibrationData):
    print(f"Received calibration: points={data.points}, size={data.width_mm}x{data.height_mm}")
    transformer.save_config(data.points, data.width_mm, data.height_mm)
    # Update Grid Dimensions
    grid_manager.update_dimensions(data.width_mm, data.height_mm)
    return {"status": "ok", "message": "Calibration saved"}

class MaskData(BaseModel):
    points: List[List[float]]

@app.post("/api/mask")
async def save_mask(data: MaskData):
    zone_manager.save_mask(data.points)
    return {"status": "ok", "message": "Mask saved"}

class ZoneModel(BaseModel):
    name: str
    type: str # 'normal', 'wheel', 'food', etc.
    points: List[List[float]]
    settings: dict = {} # Extra settings like diameter for wheel

class ZonesList(BaseModel):
    zones: List[ZoneModel]

@app.get("/api/zones")
async def get_zones():
    return {"zones": zone_manager.zones}

@app.post("/api/zones")
async def save_zones(data: ZonesList):
    # Convert Pydantic models to dicts
    zones_data = [z.model_dump() for z in data.zones]
    zone_manager.save_zones(zones_data)
    return {"status": "ok", "message": "Zones saved"}

@app.get("/api/heatmap")
async def get_heatmap():
    return grid_manager.get_heatmap_data()

class GridTagRequest(BaseModel):
    cells: List[List[int]]
    tag: str

@app.post("/api/grid/tags")
async def set_grid_tags(data: GridTagRequest):
    grid_manager.set_tags(data.cells, data.tag)
    return {"status": "ok", "message": "Tags updated"}

@app.get("/api/grid/stats")
async def get_grid_stats():
    return grid_manager.get_tag_stats()

class DetectionSettings(BaseModel):
    max_detections: int
    min_confidence: float

@app.post("/api/settings/detection")
async def update_detection_settings(settings: DetectionSettings):
    with state.lock:
        state.max_detections = settings.max_detections
        state.min_confidence = settings.min_confidence
    
    # Persist settings
    db.save_setting("max_detections", settings.max_detections)
    db.save_setting("min_confidence", settings.min_confidence)
    
    return {"status": "ok", "message": "Detection settings updated"}

@app.get("/api/history/daily")
async def get_daily_history(date: str = None):
    """
    Get history data for a specific date.
    If date is not provided, defaults to today.
    Format: YYYY-MM-DD
    """
    if date is None:
        date = datetime.now().strftime("%Y-%m-%d")
    
    logs = db.get_interval_logs(date)
    summary = db.load_daily_summary(date)
    
    return {
        "date": date,
        "summary": summary,
        "logs": logs
    }

@app.get("/api/status")
async def get_status():
    # Calculate total wheel distance
    wheel_dist_m = sum(s['distance_m'] for s in state.wheel_stats.values())
    
    return {
        "fps": "N/A", # TODO: Implement FPS counter
        "detections": state.detections,
        "max_detections": state.max_detections,
        "min_confidence": state.min_confidence,
        "total_distance_m": state.total_distance / 1000.0, # Walking distance
        "wheel_distance_m": wheel_dist_m,
        "wheel_stats": state.wheel_stats
    }

def kill_port(port):
    import subprocess
    try:
        # Find PID using netstat
        cmd = f"netstat -ano | findstr :{port}"
        # check_output will raise CalledProcessError if no match found (exit code 1)
        output = subprocess.check_output(cmd, shell=True).decode()
        
        lines = output.strip().split('\n')
        pids = set()
        for line in lines:
            parts = line.strip().split()
            # Line format: Proto Local Address Foreign Address State PID
            # TCP 0.0.0.0:8002 0.0.0.0:0 LISTENING 1234
            if len(parts) > 4 and str(port) in parts[1]:
                pid = parts[-1]
                pids.add(pid)
        
        for pid in pids:
            if pid != "0": # Don't kill system idle process
                print(f"Killing process {pid} on port {port}...")
                subprocess.run(f"taskkill /F /PID {pid}", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                time.sleep(1) # Give OS time to release port
                
    except subprocess.CalledProcessError:
        pass # No process found
    except Exception as e:
        print(f"Error killing port {port}: {e}")

if __name__ == "__main__":
    kill_port(APP_CONFIG['port'])
    uvicorn.run(app, host=APP_CONFIG['host'], port=APP_CONFIG['port'])
