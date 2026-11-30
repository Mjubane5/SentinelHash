"""SentinelHash command-line file integrity monitor.

Examples:
    python sentinel.py target_file.txt
    python sentinel.py /etc/nginx /var/www --interval 5 --log alerts.jsonl
    python sentinel.py /etc --save-baseline etc.json --once
    python sentinel.py /etc --baseline etc.json --once   # exit code 1 if changed
"""

from __future__ import annotations

import argparse
import json
import sys

from monitor import IntegrityEvent, IntegrityMonitor


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sentinel",
        description="Detect modified, deleted or newly created files using SHA-256 baselines.",
    )
    parser.add_argument("paths", nargs="+", help="files and/or directories to watch")
    parser.add_argument(
        "-i", "--interval", type=float, default=2.0, help="seconds between checks (default: 2)"
    )
    parser.add_argument(
        "-b", "--baseline", metavar="FILE", help="compare against a saved baseline instead of the current state"
    )
    parser.add_argument("--save-baseline", metavar="FILE", help="write the current baseline to FILE")
    parser.add_argument("--log", metavar="FILE", help="append each event to FILE as a JSON line")
    parser.add_argument(
        "--once",
        action="store_true",
        help="run a single check and exit (exit code 1 if any change was found)",
    )
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.interval <= 0:
        print("[!] --interval must be greater than 0", file=sys.stderr)
        return 2

    def report(event: IntegrityEvent) -> None:
        print(f"[CRITICAL] {event.describe()}")
        if args.log:
            with open(args.log, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(event.to_dict()) + "\n")

    try:
        monitor = IntegrityMonitor(args.paths, interval=args.interval, on_event=report)
    except ValueError as exc:
        print(f"[!] {exc}", file=sys.stderr)
        return 2

    if not monitor.baseline and not args.baseline:
        print("[!] None of the given paths contain readable files.", file=sys.stderr)
        return 2

    if args.baseline:
        try:
            monitor.load_baseline(args.baseline)
        except (OSError, ValueError) as exc:
            print(f"[!] Could not load baseline: {exc}", file=sys.stderr)
            return 2
        print(f"[*] Loaded baseline of {len(monitor.baseline)} file(s) from {args.baseline}")

    if args.save_baseline:
        monitor.save_baseline(args.save_baseline)
        print(f"[*] Baseline of {len(monitor.baseline)} file(s) saved to {args.save_baseline}")

    if args.once:
        events = monitor.check() if args.baseline else []
        if not events:
            print(f"[*] {len(monitor.baseline)} file(s) verified, no changes.")
        return 1 if events else 0

    print(f"[*] SentinelHash watching {len(monitor.baseline)} file(s) every {args.interval}s.")
    print("[*] Press Ctrl+C to stop.\n")
    try:
        monitor.run_forever()
    except KeyboardInterrupt:
        print("\n[*] SentinelHash shut down.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
