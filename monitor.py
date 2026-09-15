import hashlib
import threading
import time

class FileMonitor(threading.Thread):
    def __init__(self, filepath):
        super().__init__(daemon=True)
        self.filepath = filepath
        self.status = "Monitoring"
        self.alert_history = []
        self.baseline = self.calculate_hash(filepath)

    def calculate_hash(self, filepath):
        sha256_hash = hashlib.sha256()
        try:
            with open(filepath, "rb") as f:
                for byte_block in iter(lambda: f.read(4096), b""):
                    sha256_hash.update(byte_block)
            return sha256_hash.hexdigest()
        except FileNotFoundError:
            return None

    def run(self):
        while True:
            time.sleep(2)
            current = self.calculate_hash(self.filepath)
            if current and current != self.baseline:
                timestamp = time.ctime()
                self.status = "CRITICAL: Modified!"
                self.alert_history.append(f"Modified at {timestamp} (Hash: {current[:10]}...)")
                self.baseline = current
            else:
                self.status = "Healthy"
