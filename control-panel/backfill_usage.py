"""Repair missing local Skill event times from matching Codex task-start metadata."""

import argparse
try:
    from compression import zstd
except ImportError:  # Plain logs remain usable on Python 3.11–3.13.
    zstd = None
from collections import defaultdict
from datetime import datetime
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from controller import preferences_lock
from native_panel import THREAD_ID
from usage_report import invocation_timestamp


def task_times(home, missing):
    found = {}
    for folder in ("sessions", "archived_sessions"):
        root = (home / folder).resolve()
        if not root.is_relative_to(home.resolve()) or not root.is_dir():
            continue
        for path in root.rglob("rollout-*.jsonl*"):
            compressed = path.name.endswith(".jsonl.zst")
            if (compressed and zstd is None) or (not compressed and path.suffix != ".jsonl"):
                continue
            stem = path.name.removesuffix(".zst").removesuffix(".jsonl")
            thread = stem.split("_", 1)[0][-36:]
            if thread not in missing or not path.resolve().is_relative_to(root):
                continue
            with (zstd.open(path, "rb") if compressed else path.open("rb")) as stream:
                try:
                    header = json.loads(next(stream, b""))
                    if header["type"] != "session_meta" or header["payload"]["id"] != thread:
                        continue
                except (ValueError, TypeError, KeyError):
                    continue
                for line in stream:
                    if b'"task_started"' not in line:
                        continue
                    try:
                        record = json.loads(line)
                        if record["type"] != "event_msg":
                            continue
                        meta = record["payload"]
                        turn = meta["turn_id"]
                        if meta["type"] != "task_started" or turn not in missing[thread]:
                            continue
                        dt = datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00"))
                        if dt.tzinfo is None or dt.timestamp() <= 0:
                            continue
                        nanos = int(dt.timestamp()) * 1_000_000_000 + dt.microsecond * 1000
                    except (KeyError, ValueError, TypeError, AttributeError, OverflowError, OSError):
                        continue
                    found.setdefault((thread, turn), nanos)
    return found


def backfill(audit, home, *, apply=False):
    original = audit.read_bytes()
    lines = original.splitlines(keepends=True)
    candidates = {}
    missing = defaultdict(set)
    for index, line in enumerate(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict) or invocation_timestamp(row) is not None:
            continue
        thread = row.get("thread.id") or row.get("conversation.id")
        turn = row.get("turn.id")
        if all(isinstance(key, str) and THREAD_ID.fullmatch(key) for key in (thread, turn)):
            missing[thread].add(turn)
            candidates[index] = (thread, turn, row)
    if not candidates:
        return 0, 0
    times = task_times(home, missing)
    updated = 0
    for index, (thread, turn, row) in candidates.items():
        if (thread, turn) not in times:
            continue
        row.update(time=str(times[thread, turn]), timeSource="turn_started")
        ending = lines[index][len(lines[index].rstrip(b"\r\n")):]
        lines[index] = json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + ending
        updated += 1
    if apply and updated:
        with preferences_lock(audit.with_name("audit.lock")):
            if original != audit.read_bytes():
                raise RuntimeError("调用记录已更新，请重新运行。")
            with NamedTemporaryFile(dir=audit.parent, prefix="audit-before-time-", suffix=".bak", delete=False) as backup:
                backup.write(original)
            with NamedTemporaryFile(dir=audit.parent, delete=False) as output:
                output.write(b"".join(lines))
            try:
                os.replace(output.name, audit)
            finally:
                Path(output.name).unlink(missing_ok=True)
    return updated, len(candidates) - updated


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="back up and update the local audit log")
    args = parser.parse_args()
    audit = Path(__file__).resolve().parent / "data" / "audit.jsonl"
    matched, missing = backfill(audit, Path.home() / ".codex", apply=args.apply) if audit.exists() else (0, 0)
    print({"applied": args.apply, "matched": matched, "unmatched": missing})
