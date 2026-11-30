# 🛡️ SentinelHash: Cloud-Ready File Integrity Monitor (FIM)

![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)
![AWS](https://img.shields.io/badge/AWS-EC2_Tested-orange.svg)
![Security](https://img.shields.io/badge/Security-Cryptography-success.svg)

## 📌 Overview
**SentinelHash** is a lightweight File Integrity Monitor (FIM) written in Python. It records a SHA-256 baseline fingerprint of sensitive files, then keeps checking them so it can catch unauthorised changes, corruption or injected files.

It was built and tested on an **AWS EC2 Linux** server to show how it applies to cloud infrastructure security.

## 🧠 How it works
SentinelHash is built on **SHA-256**, a one-way hash function.
* Files are read in 64 KB binary chunks, so even very large files never need to fit in memory.
* Each file gets a fixed 64-character hexadecimal fingerprint.
* Because of SHA-256's **avalanche effect**, changing even one byte gives a completely different hash, which raises an alert.

On every check the engine compares the new fingerprints with the baseline and records one of three events:

| Event | Meaning |
|---|---|
| `MODIFIED` | The file's contents changed |
| `DELETED` | A file in the baseline is gone |
| `CREATED` | A new file appeared in a watched directory (e.g. a dropped web shell) |

## 🚀 Features
* **Watch files or whole directory trees**, with recursive scanning.
* **Detects modifications, deletions and new files.**
* **Saved baselines:** take a trusted snapshot at deploy time (`--save-baseline`) and check against it later, even after a reboot.
* **Automation-friendly:** `--once` exits with code `1` when changes are found, so it works from cron, CI or systemd timers.
* **JSON-lines alert log** that can feed a SIEM (Splunk, ELK, CloudWatch Logs).
* **Web dashboard** whose alerts stay raised until an operator acknowledges them.
* **Zero-dependency core:** `monitor.py` and `sentinel.py` use only the Python standard library. Flask is needed only for the dashboard.

## 🗂️ Project structure
```
monitor.py            Integrity engine (hashing, baselines, change detection)
sentinel.py           Command-line monitor
app.py                Flask web dashboard + JSON API
templates/index.html  Dashboard UI
tests/                Unit tests
```

## ⚙️ Usage

### Command line (no installation needed)
```bash
# Watch a single file (checks every 2 seconds)
python sentinel.py target_file.txt

# Watch several directories every 5 seconds and log alerts as JSON lines
python sentinel.py /etc/nginx /var/www/html --interval 5 --log alerts.jsonl

# Save a trusted baseline at deploy time...
python sentinel.py /etc/nginx --save-baseline nginx-baseline.json --once
# ...then verify against it later (exit code 1 = tampering detected)
python sentinel.py /etc/nginx --baseline nginx-baseline.json --once
```

Example alert:
```
[CRITICAL] [2026-11-30T07:18:23+00:00] MODIFIED /etc/nginx/nginx.conf  (3bfc269594ef -> fb04dcb6970e)
```

### Web dashboard
```bash
pip install -r requirements.txt
python app.py                      # http://127.0.0.1:5000
```

Set these environment variables to configure it:

| Variable | Default | Description |
|---|---|---|
| `SENTINEL_TARGETS` | `target_file.txt` | Paths to watch, separated by `:` (Linux) or `;` (Windows) |
| `SENTINEL_INTERVAL` | `2` | Seconds between checks |
| `SENTINEL_HOST` | `127.0.0.1` | Interface to bind |
| `SENTINEL_PORT` | `5000` | Port |

API endpoints:

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/status` | Current status, file count and event history |
| `POST` | `/api/acknowledge` | Clear the alert state |
| `POST` | `/api/rebaseline` | Trust every watched file as it is now |

> ⚠️ The dashboard has no authentication and listens only on localhost by default. On a cloud server, reach it through an SSH tunnel (`ssh -L 5000:localhost:5000 ec2-user@host`) rather than opening the port to the internet.

### 🐳 Docker
The image runs as an unprivileged user, has a read-only filesystem and no Linux capabilities. The watched folder is mounted read-only.

```bash
# Dashboard on http://127.0.0.1:5000, watching /etc/nginx
WATCH_DIR=/etc/nginx docker compose up -d --build

# One-off CLI check against a saved baseline (exit code 1 = tampering)
docker build -t sentinelhash .
docker run --rm -v /etc/nginx:/watched:ro -v "$PWD/baselines:/baselines" sentinelhash \
    python sentinel.py /watched --save-baseline /baselines/nginx.json --once
docker run --rm -v /etc/nginx:/watched:ro -v "$PWD/baselines:/baselines" sentinelhash \
    python sentinel.py /watched --baseline /baselines/nginx.json --once
```

> The container user is UID `10001`. On Linux, create the baselines folder first and make it writable for that user: `mkdir -p baselines && sudo chown 10001 baselines`.

## 🧪 Running the tests
```bash
python -m unittest discover -s tests -v
```

## 🖥️ Part of the Security Console
SentinelHash also powers the file integrity side of the [**Security Console**](https://github.com/Mjubane5/security-console): one web UI with login, live alerts, Prometheus metrics and Grafana dashboards.

## 🔭 Possible next steps
* Email, Slack or webhook notifications on alerts
* Real-time detection with OS file events (inotify / ReadDirectoryChangesW)
* Signed baselines so an attacker can't quietly rewrite the trusted snapshot
