from flask import Flask, render_template, jsonify
from monitor import FileMonitor
import os

app = Flask(__name__)

# Create dummy file if not exists for testing
if not os.path.exists("target_file.txt"):
    with open("target_file.txt", "w") as f:
        f.write("Initial content")

monitor = FileMonitor("target_file.txt")
monitor.start()

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/status")
def status():
    return jsonify({
        "status": monitor.status,
        "history": monitor.alert_history
    })

if __name__ == "__main__":
    app.run(debug=True, port=5000)
