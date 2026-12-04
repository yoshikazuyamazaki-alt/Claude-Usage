"""Ask Claude Code for the plan limits now, and record them (see README.md).

Run every 10 minutes by the scheduled task "Claude-Usage poll" (Library
tools/pc-setup, setup.cmd task). It starts the Claude Code CLI in SDK mode and
sends one control request, get_usage with skip_behaviors (its description:
"for callers that need only the plan rate limits, such as a usage meter").
No prompt is sent, so no tokens are used. Not a documented interface.

Writes data/<PC>-live.jsonl: one line when a value changes.
Writes %LOCALAPPDATA%/pc-setup/claude-usage-poll.txt: "OK <time> ..." or
"ERROR <time> ...", which the logon check shows when it is an error.
Exit 0: recorded or unchanged. Exit 2: failed.
"""
import glob
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
PC = os.environ.get("COMPUTERNAME", "unknown-pc")
JST = timezone(timedelta(hours=9))
STATUS = Path(os.environ.get("LOCALAPPDATA", str(Path.home())), "pc-setup", "claude-usage-poll.txt")
WINDOWS = ("five_hour", "seven_day")
TIMEOUT_SEC = 60


def now():
    return datetime.now(JST).isoformat(timespec="seconds")


def find_cli():
    """The newest Claude Code CLI: the VS Code extension's, else the desktop app's."""
    home = Path.home()
    ext = sorted(glob.glob(str(home / ".vscode" / "extensions" / "anthropic.claude-code-*"
                               / "resources" / "native-binary" / "claude.exe")),
                 key=os.path.getmtime)
    if ext:
        return ext[-1]
    local = os.environ.get("LOCALAPPDATA", "")
    app = sorted(glob.glob(os.path.join(local, "Claude-Data", "*", "claude-code", "**", "claude.exe"),
                           recursive=True), key=os.path.getmtime)
    if app:
        return app[-1]
    raise RuntimeError("Claude Code CLI (claude.exe) not found")


def ask_usage(cli):
    p = subprocess.Popen([cli, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         cwd=os.environ.get("TEMP") or str(Path.home()),
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        for req in ({"type": "control_request", "request_id": "init", "request": {"subtype": "initialize"}},
                    {"type": "control_request", "request_id": "usage",
                     "request": {"subtype": "get_usage", "skip_behaviors": True}}):
            p.stdin.write((json.dumps(req) + "\n").encode("utf-8"))
        p.stdin.flush()
        deadline = time.time() + TIMEOUT_SEC
        while time.time() < deadline:
            line = p.stdout.readline()
            if not line:
                break
            try:
                d = json.loads(line.decode("utf-8"))
            except ValueError:
                continue
            r = d.get("response") or {}
            if d.get("type") == "control_response" and r.get("request_id") == "usage":
                if r.get("subtype") != "success":
                    raise RuntimeError(f"get_usage failed: {r.get('error')}")
                return r.get("response") or {}
        raise RuntimeError("no answer to get_usage")
    finally:
        try:
            p.stdin.close()
            p.wait(10)
        except Exception:  # noqa: BLE001 - make sure the CLI does not linger
            p.kill()


def windows_of(usage):
    rl = usage.get("rate_limits")
    if not isinstance(rl, dict):
        raise RuntimeError(f"no rate_limits (rate_limits_available={usage.get('rate_limits_available')})")
    out = {}
    for name, v in rl.items():
        if isinstance(v, dict) and v.get("utilization") is not None and v.get("resets_at"):
            ts = datetime.fromisoformat(str(v["resets_at"]).replace("Z", "+00:00"))
            out[name] = {"pct": v["utilization"], "resets_at": ts.astimezone(JST).isoformat(timespec="minutes")}
    for need in WINDOWS:
        if need in out:
            continue
        # A window that has not started yet (no use since its last reset) has
        # no reset time: nothing to record, not an error. Seen 2026-12-02 in the
        # logon cache (pct 0, resets_at null) and 2026-12-03 21:36 here, after
        # the 5-hour window reset at 20:20.
        v = rl.get(need)
        if isinstance(v, dict) and "resets_at" in v and not v.get("resets_at"):
            continue
        raise RuntimeError(f"rate_limits.{need}.utilization not found")
    return out


def not_started(usage):
    """Names of the windows in WINDOWS that have not started (see windows_of)."""
    rl = usage.get("rate_limits") or {}
    return [n for n in WINDOWS
            if isinstance(rl.get(n), dict) and "resets_at" in rl[n] and not rl[n].get("resets_at")]


def last_windows(path):
    try:
        with open(path, "rb") as h:
            h.seek(0, os.SEEK_END)
            h.seek(max(0, h.tell() - 4096))
            lines = h.read().splitlines()
        return json.loads(lines[-1].decode("utf-8")).get("windows") if lines else None
    except (OSError, ValueError, IndexError):
        return None


def write_status(text):
    STATUS.parent.mkdir(parents=True, exist_ok=True)
    with open(STATUS, "w", encoding="utf-8", newline="\n") as h:
        h.write(text + "\n")


def main():
    try:
        usage = ask_usage(find_cli())
        windows = windows_of(usage)
        path = DATA / f"{PC}-live.jsonl"
        summary = " ".join(f"{k}={v['pct']}%" for k, v in sorted(windows.items()))
        summary += "".join(f" {n}=not-started" for n in not_started(usage))
        if not windows:
            write_status(f"OK {now()} nothing to record{summary}")
            return 0
        if last_windows(path) != windows:
            DATA.mkdir(exist_ok=True)
            row = {"at": now(), "pc": PC, "source": "poll", "windows": windows}
            with open(path, "a", encoding="utf-8", newline="\n") as h:
                h.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            write_status(f"OK {now()} recorded {summary}")
        else:
            write_status(f"OK {now()} unchanged {summary}")
        return 0
    except Exception as e:  # noqa: BLE001 - every failure is reported the same way
        write_status(f"ERROR {now()} {type(e).__name__}: {e}")
        print(f"claude-usage poll: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
