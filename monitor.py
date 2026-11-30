"""Core integrity-monitoring engine for SentinelHash.

The engine takes a SHA-256 baseline of every watched file (single files or
whole directory trees), then periodically re-hashes them and records an event
whenever a file is MODIFIED, DELETED or CREATED.

Only the Python standard library is used, so the engine can run on a bare
cloud server. The Flask dashboard (app.py) and the CLI (sentinel.py) are thin
wrappers around this module.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Callable, Dict, Iterable, List, Optional

CHUNK_SIZE = 64 * 1024

MODIFIED = "MODIFIED"
DELETED = "DELETED"
CREATED = "CREATED"


def sha256_of(path: str) -> Optional[str]:
    """Return the SHA-256 hex digest of *path*, or None if it can't be read.

    The file is read in chunks so large files never have to fit in memory.
    """
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            for block in iter(lambda: handle.read(CHUNK_SIZE), b""):
                digest.update(block)
    except (FileNotFoundError, IsADirectoryError, PermissionError):
        return None
    return digest.hexdigest()


@dataclass
class IntegrityEvent:
    """A single detected change to a watched file."""

    kind: str
    path: str
    old_hash: Optional[str]
    new_hash: Optional[str]
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )

    def to_dict(self) -> dict:
        return asdict(self)

    def describe(self) -> str:
        old = (self.old_hash or "-")[:12]
        new = (self.new_hash or "-")[:12]
        return f"[{self.timestamp}] {self.kind:<8} {self.path}  ({old} -> {new})"


class IntegrityMonitor:
    """Watches a set of files/directories and reports integrity violations.

    Use :meth:`check` for a single synchronous pass, or :meth:`start` to run
    checks on a background thread every ``interval`` seconds.
    """

    def __init__(
        self,
        targets: Iterable[str],
        interval: float = 2.0,
        on_event: Optional[Callable[[IntegrityEvent], None]] = None,
        max_history: int = 500,
    ) -> None:
        self.targets = [os.path.abspath(t) for t in targets]
        if not self.targets:
            raise ValueError("At least one file or directory must be watched.")
        self.interval = interval
        self.on_event = on_event
        self.max_history = max_history

        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self.baseline: Dict[str, str] = {}
        self.history: List[IntegrityEvent] = []
        self.unacknowledged = 0
        self.last_check: Optional[str] = None
        self.reset_baseline()

    # ------------------------------------------------------------------ files
    def _collect_files(self) -> List[str]:
        """Expand the watched targets into a sorted list of file paths."""
        files = set()
        for target in self.targets:
            if os.path.isdir(target):
                for root, dirs, names in os.walk(target):
                    dirs[:] = [d for d in dirs if not d.startswith(".")]
                    for name in names:
                        files.add(os.path.join(root, name))
            elif os.path.isfile(target):
                files.add(target)
        return sorted(files)

    def _snapshot(self) -> Dict[str, str]:
        snapshot = {}
        for path in self._collect_files():
            digest = sha256_of(path)
            if digest is not None:
                snapshot[path] = digest
        return snapshot

    # --------------------------------------------------------------- baseline
    def reset_baseline(self) -> None:
        """Accept the current state of every watched file as trusted."""
        snapshot = self._snapshot()
        with self._lock:
            self.baseline = snapshot

    def save_baseline(self, path: str) -> None:
        with self._lock:
            data = dict(self.baseline)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)

    def load_baseline(self, path: str) -> None:
        """Load a previously saved baseline (e.g. one taken at deploy time)."""
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError(f"{path} does not contain a valid baseline.")
        with self._lock:
            self.baseline = {str(k): str(v) for k, v in data.items()}

    # ----------------------------------------------------------------- checks
    def check(self) -> List[IntegrityEvent]:
        """Run one integrity pass and return the events it found.

        After reporting, the baseline is moved forward so each change is
        reported once. Alerts stay "unacknowledged" until :meth:`acknowledge`.
        """
        current = self._snapshot()
        events: List[IntegrityEvent] = []

        with self._lock:
            for path, old in self.baseline.items():
                new = current.get(path)
                if new is None:
                    events.append(IntegrityEvent(DELETED, path, old, None))
                elif new != old:
                    events.append(IntegrityEvent(MODIFIED, path, old, new))
            for path, new in current.items():
                if path not in self.baseline:
                    events.append(IntegrityEvent(CREATED, path, None, new))

            self.baseline = current
            self.history.extend(events)
            if len(self.history) > self.max_history:
                del self.history[: len(self.history) - self.max_history]
            self.unacknowledged += len(events)
            self.last_check = datetime.now(timezone.utc).isoformat(timespec="seconds")

        if self.on_event:
            for event in events:
                self.on_event(event)
        return events

    def acknowledge(self) -> None:
        """Mark all current alerts as seen, returning the status to healthy."""
        with self._lock:
            self.unacknowledged = 0

    @property
    def status(self) -> str:
        with self._lock:
            pending = self.unacknowledged
        if pending:
            return f"ALERT: {pending} unacknowledged change(s)"
        return "Healthy"

    def summary(self) -> dict:
        """A JSON-friendly snapshot of the monitor's state."""
        status = self.status
        with self._lock:
            return {
                "status": status,
                "healthy": self.unacknowledged == 0,
                "unacknowledged": self.unacknowledged,
                "watched_targets": list(self.targets),
                "files_tracked": len(self.baseline),
                "interval_seconds": self.interval,
                "last_check": self.last_check,
                "history": [e.to_dict() for e in reversed(self.history)],
            }

    # ------------------------------------------------------------- threading
    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                self.check()
            except Exception as exc:  # keep monitoring even if one pass fails
                print(f"[!] SentinelHash check failed: {exc}")

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="SentinelHash", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=self.interval + 1)

    def run_forever(self) -> None:
        """Block and check in the foreground until interrupted."""
        while True:
            time.sleep(self.interval)
            self.check()
