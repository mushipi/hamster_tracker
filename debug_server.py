import requests
import time

def check_server():
    url = "http://127.0.0.1:8000/"
    try:
        print(f"Checking {url}...")
        response = requests.get(url, timeout=5)
        print(f"Status Code: {response.status_code}")
        print(f"Content: {response.text[:200]}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_server()
