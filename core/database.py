import sqlite3
import json
import time
from datetime import datetime
import os
import threading

DB_PATH = "hamster_data.db"

class Database:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super(Database, cls).__new__(cls)
                    cls._instance.init_db()
        return cls._instance

    def init_db(self):
        self.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        self.cursor = self.conn.cursor()
        self.create_tables()

    def create_tables(self):
        # Interval Logs (30s granular data)
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS interval_logs (
                timestamp TEXT PRIMARY KEY,
                duration_sec REAL,
                distance_m REAL,
                wheel_m REAL,
                wheel_rotations INTEGER,
                zone_durations_json TEXT
            )
        ''')

        # Daily Summary (Aggregated per day)
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS daily_summary (
                date TEXT PRIMARY KEY,
                total_distance_m REAL,
                wheel_distance_m REAL,
                wheel_rotations INTEGER,
                updated_at TEXT
            )
        ''')

        # Grid Heatmap (Daily snapshot)
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS grid_heatmap (
                date TEXT PRIMARY KEY,
                data_json TEXT
            )
        ''')

        # App Settings (Key-Value store)
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        ''')
        self.conn.commit()

    def save_setting(self, key, value):
        try:
            with self._lock:
                self.cursor.execute('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (key, str(value)))
                self.conn.commit()
        except Exception as e:
            print(f"Error saving setting {key}: {e}")

    def load_setting(self, key, default=None):
        try:
            with self._lock:
                self.cursor.execute('SELECT value FROM settings WHERE key = ?', (key,))
                row = self.cursor.fetchone()
                return row[0] if row else default
        except Exception as e:
            print(f"Error loading setting {key}: {e}")
            return default

    def log_interval_stats(self, stats):
        """
        stats: dict containing:
            timestamp (ISO format), duration_sec, distance_m, wheel_m, wheel_rotations, zone_durations (dict)
        """
        try:
            with self._lock:
                self.cursor.execute('''
                    INSERT INTO interval_logs (timestamp, duration_sec, distance_m, wheel_m, wheel_rotations, zone_durations_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (
                    stats['timestamp'],
                    stats['duration_sec'],
                    stats['distance_m'],
                    stats['wheel_m'],
                    stats['wheel_rotations'],
                    json.dumps(stats['zone_durations'])
                ))
                self.conn.commit()
        except Exception as e:
            print(f"Error logging interval stats: {e}")

    def update_daily_summary(self, date_str, stats):
        """
        stats: dict containing accumulated values for the day:
            total_distance_m, wheel_distance_m, wheel_rotations
        """
        try:
            with self._lock:
                now = datetime.now().isoformat()
                self.cursor.execute('''
                    INSERT INTO daily_summary (date, total_distance_m, wheel_distance_m, wheel_rotations, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(date) DO UPDATE SET
                        total_distance_m = excluded.total_distance_m,
                        wheel_distance_m = excluded.wheel_distance_m,
                        wheel_rotations = excluded.wheel_rotations,
                        updated_at = excluded.updated_at
                ''', (
                    date_str,
                    stats['total_distance_m'],
                    stats['wheel_distance_m'],
                    stats['wheel_rotations'],
                    now
                ))
                self.conn.commit()
        except Exception as e:
            print(f"Error updating daily summary: {e}")

    def save_heatmap(self, date_str, grid_data):
        """
        grid_data: dict returned by grid_manager.get_heatmap_data()
        """
        try:
            with self._lock:
                self.cursor.execute('''
                    INSERT INTO grid_heatmap (date, data_json)
                    VALUES (?, ?)
                    ON CONFLICT(date) DO UPDATE SET
                        data_json = excluded.data_json
                ''', (
                    date_str,
                    json.dumps(grid_data)
                ))
                self.conn.commit()
        except Exception as e:
            print(f"Error saving heatmap: {e}")

    def load_daily_summary(self, date_str):
        try:
            with self._lock:
                self.cursor.execute('SELECT total_distance_m, wheel_distance_m, wheel_rotations FROM daily_summary WHERE date = ?', (date_str,))
                row = self.cursor.fetchone()
                if row:
                    return {
                        "total_distance_m": row[0],
                        "wheel_distance_m": row[1],
                        "wheel_rotations": row[2]
                    }
                return None
        except Exception as e:
            print(f"Error loading daily summary: {e}")
            return None

    def load_heatmap(self, date_str):
        try:
            with self._lock:
                self.cursor.execute('SELECT data_json FROM grid_heatmap WHERE date = ?', (date_str,))
                row = self.cursor.fetchone()
                if row:
                    return json.loads(row[0])
                return None
        except Exception as e:
            print(f"Error loading heatmap: {e}")
            return None

    def get_interval_logs(self, date_str):
        """
        Retrieve all interval logs for a specific date (YYYY-MM-DD).
        """
        try:
            with self._lock:
                # Filter by timestamp string matching the date
                # timestamp format is ISO: YYYY-MM-DDTHH:MM:SS.ssssss
                # We can use LIKE 'YYYY-MM-DD%'
                query_date = f"{date_str}%"
                self.cursor.execute('''
                    SELECT timestamp, duration_sec, distance_m, wheel_m, wheel_rotations, zone_durations_json 
                    FROM interval_logs 
                    WHERE timestamp LIKE ? 
                    ORDER BY timestamp ASC
                ''', (query_date,))
                
                rows = self.cursor.fetchall()
                logs = []
                for row in rows:
                    logs.append({
                        "timestamp": row[0],
                        "duration_sec": row[1],
                        "distance_m": row[2],
                        "wheel_m": row[3],
                        "wheel_rotations": row[4],
                        "zone_durations": json.loads(row[5]) if row[5] else {}
                    })
                return logs
        except Exception as e:
            print(f"Error getting interval logs: {e}")
            return []
