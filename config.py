"""
Hamster Tracker Configuration
"""
import os

# Camera Configuration (Reolink RLC-510A)
CAMERA_CONFIG = {
    'ip': '192.168.31.85',
    'http_port': 8000,
    'rtsp_port': 554,
    'username': 'admin',
    'password': '894890aa',
}

# Stream URLs
STREAM_CONFIG = {
    'main': f"rtsp://{CAMERA_CONFIG['username']}:{CAMERA_CONFIG['password']}@{CAMERA_CONFIG['ip']}:{CAMERA_CONFIG['rtsp_port']}/h264Preview_01_main",
    'sub': f"rtsp://{CAMERA_CONFIG['username']}:{CAMERA_CONFIG['password']}@{CAMERA_CONFIG['ip']}:{CAMERA_CONFIG['rtsp_port']}/h264Preview_01_sub",
}

"""
Hamster Tracker Configuration
"""
import os

# Camera Configuration (Reolink RLC-510A)
CAMERA_CONFIG = {
    'ip': '192.168.31.85',
    'http_port': 8000,
    'rtsp_port': 554,
    'username': 'admin',
    'password': '894890aa',
}

# Stream URLs
STREAM_CONFIG = {
    'main': f"rtsp://{CAMERA_CONFIG['username']}:{CAMERA_CONFIG['password']}@{CAMERA_CONFIG['ip']}:{CAMERA_CONFIG['rtsp_port']}/h264Preview_01_main",
    'sub': f"rtsp://{CAMERA_CONFIG['username']}:{CAMERA_CONFIG['password']}@{CAMERA_CONFIG['ip']}:{CAMERA_CONFIG['rtsp_port']}/h264Preview_01_sub",
}

# YOLO Model Path
MODEL_PATH = r"C:\Users\lovet\sauce\yolov11_ham\runs\hamster_detect\weights\best.pt"

# Application Settings
APP_CONFIG = {
    'host': '0.0.0.0',
    'port': 8003,
    'data_dir': 'data',
}

# Ensure data directory exists
os.makedirs(APP_CONFIG['data_dir'], exist_ok=True)
