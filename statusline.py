"""Claude Code status line: show the plan limits, and record them (see README.md).

Claude Code runs this after each response with a JSON object on stdin. Its
rate_limits ({five_hour: {used_percentage, resets_at}, seven_day: {...}}) is
updated from every API response, so it is fresher than ~/.claude.json.
Not a documented field: when it is missing, the status line says so.

Writes data/<PC>-live.jsonl: one line when a value changes. Never raises and
always exits 0, so a fault here cannot get in the way of Claude Code.
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
PC = os.environ.get("COMPUTERNAME", "unknown-pc")
JST = timezone(timedelta(hours=9))
WINDOWS = ("five_hour", "seven_day")


def iso(sec):
    return datetime.fromtimestamp(sec, timezone.utc).astimezone(JST).isoformat(timespec="minutes")


def last_line(path):
    try:
        with open(path, "rb") as h:
            h.seek(0, os.SEEK_END)
            pos = h.tell()
            h.seek(max(0, pos - 4096))
            lines = h.read().splitlines()
        return json.loads(lines[-1].decode("utf-8")) if lines else None
    except (OSError, ValueError, IndexError):
        return None


def record(rl, session):
    windows = {}
    for w in WINDOWS:
        v = rl.get(w)
        if isinstance(v, dict) and v.get("used_percentage") is not None:
            windows[w] = {"pct": v["used_percentage"],
                          "resets_at": iso(v["resets_at"]) if isinstance(v.get("resets_at"), (int, float)) else v.get("resets_at")}
    if not windows:
        return
    path = DATA / f"{PC}-live.jsonl"
    prev = last_line(path)
    if prev and prev.get("windows") == windows:
        return
    row = {"at": datetime.now(JST).isoformat(timespec="seconds"), "pc": PC, "session": session, "windows": windows}
    DATA.mkdir(exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as h:
        h.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def main():
    text = "Claude-Usage: no rate_limits"
    try:
        d = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        rl = d.get("rate_limits")
        if isinstance(rl, dict):
            record(rl, d.get("session_id") or "")
            parts = []
            for w, label in (("five_hour", "5h"), ("seven_day", "7d")):
                v = rl.get(w) or {}
                if v.get("used_percentage") is not None:
                    reset = iso(v["resets_at"])[11:16] if w == "five_hour" and isinstance(v.get("resets_at"), (int, float)) else ""
                    parts.append(f"{label} {round(v['used_percentage'])}%" + (f" (reset {reset})" if reset else ""))
            if parts:
                text = " / ".join(parts)
    except Exception as e:  # noqa: BLE001 - the status line must never fail
        text = f"Claude-Usage: {type(e).__name__}"
    sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
