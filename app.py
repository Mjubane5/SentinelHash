"""SentinelHash web dashboard.

Configuration (environment variables):
    SENTINEL_TARGETS   paths to watch, separated by the OS path separator
                       (":" on Linux/macOS, ";" on Windows). Default: target_file.txt
    SENTINEL_INTERVAL  seconds between checks. Default: 2
    SENTINEL_HOST      interface to bind. Default: 127.0.0.1 (local only)
    SENTINEL_PORT      port to listen on. Default: 5000
"""

from __future__ import annotations

import os

from flask import Flask, jsonify, render_template

from monitor import IntegrityMonitor

DEFAULT_TARGET = "target_file.txt"


def create_app(monitor: IntegrityMonitor) -> Flask:
    app = Flask(__name__)

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/api/status")
    def status():
        return jsonify(monitor.summary())

    @app.route("/api/acknowledge", methods=["POST"])
    def acknowledge():
        monitor.acknowledge()
        return jsonify(monitor.summary())

    @app.route("/api/rebaseline", methods=["POST"])
    def rebaseline():
        monitor.reset_baseline()
        monitor.acknowledge()
        return jsonify(monitor.summary())

    return app


def monitor_from_env() -> IntegrityMonitor:
    raw = os.environ.get("SENTINEL_TARGETS", DEFAULT_TARGET)
    targets = [t for t in raw.split(os.pathsep) if t.strip()]
    if targets == [DEFAULT_TARGET] and not os.path.exists(DEFAULT_TARGET):
        with open(DEFAULT_TARGET, "w", encoding="utf-8") as handle:
            handle.write("Initial content")
    interval = float(os.environ.get("SENTINEL_INTERVAL", "2"))
    return IntegrityMonitor(targets, interval=interval)


if __name__ == "__main__":
    monitor = monitor_from_env()
    monitor.start()
    host = os.environ.get("SENTINEL_HOST", "127.0.0.1")
    port = int(os.environ.get("SENTINEL_PORT", "5000"))
    print(f"[*] Watching {len(monitor.baseline)} file(s). Dashboard: http://{host}:{port}")
    # debug=False: the Werkzeug debugger allows code execution and must never be exposed.
    create_app(monitor).run(host=host, port=port, debug=False)
