"""Collect Claude usage on this PC into data/ (see README.md).

  python collect.py            limits + sessions
  python collect.py --limits   limits only

data/<PC>.jsonl           one line per new plan-limit snapshot (account-wide %)
data/<PC>-sessions.jsonl  one line per Claude Code / Cowork session (title; per hour: tokens,
                          responses, active_min = 5-minute slots with a response x 5)
data/<PC>-hits.jsonl      one line per plan-limit hit the desktop app logged (all windows' %)
data/chat-messages/YYYY-MM.csv  the chat messages CSV downloaded for that month (copied as is)

Exit 0: done. Exit 2: an expected item was not found (the app changed its format).
Messages are ASCII so the logon check (Windows PowerShell 5.1) can show them.
"""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
PC = os.environ.get("COMPUTERNAME", "unknown-pc")
JST = timezone(timedelta(hours=9))
# one session-hour in data/<PC>-sessions.jsonl. active_min was added on
# 2026-12-01; rows kept from before (transcripts since deleted) have 5 items.
TOKENS = ("input", "output", "cache_create", "cache_read", "requests", "active_min")


class FormatChanged(Exception):
    pass


def jst(dt):
    return dt.astimezone(JST).isoformat(timespec="seconds")


def parse_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def read_jsonl(path):
    if not path.exists():
        return []
    out = []
    with open(path, encoding="utf-8") as h:
        for line in h:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def write_jsonl(path, rows):
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as h:
        for r in rows:
            h.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
    tmp.replace(path)


# ---------------------------------------------------------------------------
# Plan limits: the snapshot Claude Code keeps in ~/.claude.json
# (cachedUsageUtilization; not a documented format).
# ---------------------------------------------------------------------------

def read_limit_snapshot():
    path = Path.home() / ".claude.json"
    if not path.exists():
        raise FormatChanged(f"{path} not found (is Claude Code signed in on this PC?)")
    with open(path, encoding="utf-8") as h:
        cfg = json.load(h)
    c = cfg.get("cachedUsageUtilization")
    if not isinstance(c, dict):
        raise FormatChanged("~/.claude.json has no cachedUsageUtilization")
    u = c.get("utilization")
    ms = c.get("fetchedAtMs")
    if not isinstance(u, dict) or not isinstance(ms, int):
        raise FormatChanged("cachedUsageUtilization has no utilization / fetchedAtMs")
    windows = {}
    for name, v in u.items():
        if isinstance(v, dict) and v.get("utilization") is not None and "resets_at" in v:
            windows[name] = {"pct": v["utilization"], "resets_at": v["resets_at"]}
    for need in ("five_hour", "seven_day"):
        if need not in windows:
            raise FormatChanged(f"cachedUsageUtilization.utilization.{need}.utilization not found")
    account = c.get("accountUuid") or ""
    return {
        "pc": PC,
        "fetched_ms": ms,
        "fetched_at": jst(datetime.fromtimestamp(ms / 1000, timezone.utc)),
        "collected_at": jst(datetime.now(timezone.utc)),
        "account": hashlib.sha256(account.encode()).hexdigest()[:8] if account else "",
        "windows": windows,
    }


def collect_limits():
    snap = read_limit_snapshot()
    path = DATA / f"{PC}.jsonl"
    rows = read_jsonl(path)
    if any(r.get("fetched_ms") == snap["fetched_ms"] for r in rows):
        return f"limits: no new snapshot (last fetched {snap['fetched_at']})"
    rows.append(snap)
    write_jsonl(path, rows)
    w = snap["windows"]
    return f"limits: added {snap['fetched_at']} 5h={w['five_hour']['pct']}% 7d={w['seven_day']['pct']}%"


# ---------------------------------------------------------------------------
# Sessions: Claude Code transcripts (~/.claude/projects) and Cowork transcripts
# (desktop app, local-agent-mode-sessions/<...>/local_<id>/.claude/projects).
# One API response is written as several lines; each is counted once.
# ---------------------------------------------------------------------------

def walk_jsonl(top):
    for dirpath, _dirs, files in os.walk(top):  # os.walk also enters hidden .claude folders
        for f in files:
            if f.endswith(".jsonl") and f != "audit.jsonl":  # audit.jsonl holds partial (streaming) counts
                yield Path(dirpath) / f


def code_session_id(path):
    parts = path.parts
    return parts[-3] if len(parts) >= 3 and parts[-2] == "subagents" else path.stem


def cowork_roots():
    bases = []
    local = os.environ.get("LOCALAPPDATA")
    roaming = os.environ.get("APPDATA")
    if local:
        bases += sorted(Path(local, "Claude-Data").glob("*/local-agent-mode-sessions"))
    if roaming:
        bases.append(Path(roaming, "Claude", "local-agent-mode-sessions"))
    seen = set()
    for base in bases:
        if not base.is_dir():
            continue
        for meta in base.rglob("local_*.json"):
            folder = meta.with_suffix("")
            if folder.is_dir() and folder.resolve() not in seen:
                seen.add(folder.resolve())
                yield meta, folder


def read_cowork_meta(meta):
    with open(meta, encoding="utf-8") as h:
        m = json.load(h)
    folders = m.get("userSelectedFolders") or []
    project = Path(folders[0]).name if folders else "cowork"
    return m.get("title") or "", project


def scan_sessions():
    responses = {}   # (message id, request id) -> response
    titles = {}      # (source, session) -> title
    projects = {}    # (source, session) -> project

    def scan_file(path, source, session):
        key_s = (source, session)
        with open(path, encoding="utf-8") as h:
            for line in h:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get("type") == "ai-title" and source == "code" and d.get("aiTitle"):
                    titles[key_s] = d["aiTitle"]
                    continue
                m = d.get("message")
                if not (isinstance(m, dict) and isinstance(m.get("usage"), dict)):
                    continue
                if m.get("model") == "<synthetic>" or not d.get("timestamp"):
                    continue
                if source == "code" and key_s not in projects and d.get("cwd"):
                    projects[key_s] = Path(d["cwd"]).name
                u = m["usage"]
                r = {
                    "session": key_s,
                    "ts": parse_ts(d["timestamp"]),
                    "model": m.get("model") or "?",
                    "input": u.get("input_tokens") or 0,
                    "output": u.get("output_tokens") or 0,
                    "cache_create": u.get("cache_creation_input_tokens") or 0,
                    "cache_read": u.get("cache_read_input_tokens") or 0,
                }
                k = (m.get("id"), d.get("requestId"))
                old = responses.get(k)
                if old is None or r["output"] > old["output"]:
                    responses[k] = r

    code_root = Path.home() / ".claude" / "projects"
    if code_root.is_dir():
        for p in walk_jsonl(code_root):
            scan_file(p, "code", code_session_id(p))
    for meta, folder in cowork_roots():
        session = folder.name
        title, project = read_cowork_meta(meta)
        titles[("cowork", session)] = title
        projects[("cowork", session)] = project
        for p in walk_jsonl(folder):
            scan_file(p, "cowork", session)

    sessions = {}
    slots = {}       # (source, session) -> hour -> 5-minute slots that had a response
    for r in responses.values():
        source, session = r["session"]
        s = sessions.setdefault(r["session"], {
            "pc": PC, "source": source, "session": session,
            "project": projects.get(r["session"], ""), "title": titles.get(r["session"], ""),
            "first": r["ts"], "last": r["ts"], "models": {}, "hours": {},
        })
        s["first"] = min(s["first"], r["ts"])
        s["last"] = max(s["last"], r["ts"])
        s["models"][r["model"]] = s["models"].get(r["model"], 0) + 1
        local = r["ts"].astimezone(JST)
        hour = local.strftime("%Y-%m-%dT%H")
        h = s["hours"].setdefault(hour, [0] * len(TOKENS))
        for i, f in enumerate(TOKENS[:4]):
            h[i] += r[f]
        h[4] += 1
        slots.setdefault(r["session"], {}).setdefault(hour, set()).add(local.minute // 5)
    for key, s in sessions.items():
        s["first"], s["last"] = jst(s["first"]), jst(s["last"])
        for hour, h in s["hours"].items():
            h[5] = len(slots[key][hour]) * 5   # active_min: 5-minute slots with a response, x 5
    return sessions


def collect_sessions():
    found = scan_sessions()
    path = DATA / f"{PC}-sessions.jsonl"
    # Keep sessions whose transcripts were deleted (Claude Code removes old ones).
    merged = {(r["source"], r["session"]): r for r in read_jsonl(path)}
    merged.update(found)
    rows = sorted(merged.values(), key=lambda r: (r["first"], r["source"], r["session"]))
    write_jsonl(path, rows)
    return f"sessions: {len(found)} found on this PC, {len(rows)} kept"


# ---------------------------------------------------------------------------
# Limit hits: the desktop app (claude.ai) logs a failed request when a chat
# runs into a plan limit. The error carries every window's utilization
# (1.0 = 100%) and reset time. Not a documented format; lines that do not
# parse are skipped, since the log also holds unrelated errors.
# ---------------------------------------------------------------------------

LIMIT_NAMES = {"5h": "five_hour", "7d": "seven_day"}


def desktop_logs():
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return []
    return sorted(Path(local, "Claude", "Logs").glob("claude.ai-web*.log"))


def scan_limit_hits():
    hits = {}
    marker = "[COMPLETION] Request failed "
    for log in desktop_logs():
        with open(log, encoding="utf-8", errors="replace") as h:
            for line in h:
                if marker not in line or "exceeded_limit" not in line:
                    continue
                try:
                    at = datetime.strptime(line[:19], "%Y-%m-%d %H:%M:%S").astimezone()  # the log is in local time
                    err = json.loads(json.loads(line.split(marker, 1)[1])["message"])
                except (ValueError, KeyError, TypeError):
                    continue
                windows = {}
                for k, v in (err.get("windows") or {}).items():
                    if isinstance(v, dict) and v.get("utilization") is not None and isinstance(v.get("resets_at"), (int, float)):
                        windows[LIMIT_NAMES.get(k, k)] = {
                            "pct": round(v["utilization"] * 100),
                            "resets_at": jst(datetime.fromtimestamp(v["resets_at"], timezone.utc)),
                            "status": v.get("status", ""),
                        }
                if windows:
                    row = {"pc": PC, "at": jst(at), "source": "desktop-log", "windows": windows}
                    hits[(row["at"], json.dumps(windows, sort_keys=True))] = row
    return hits


def collect_limit_hits():
    path = DATA / f"{PC}-hits.jsonl"
    # Keep hits from logs the app has since rotated away.
    merged = {(r["at"], json.dumps(r["windows"], sort_keys=True)): r for r in read_jsonl(path)}
    found = scan_limit_hits()
    merged.update(found)
    rows = sorted(merged.values(), key=lambda r: r["at"])
    write_jsonl(path, rows)
    return f"limit hits: {len(found)} in the desktop app's log, {len(rows)} kept"


# ---------------------------------------------------------------------------
# Chat messages: the operator downloads claude_ai_chat_YYYY-MM_messages.csv
# (one row per message sent: 日時, チャット名, プロジェクト; UTF-8 with BOM) into
# Downloads. It is copied to data/chat-messages/YYYY-MM.csv as it is; build.py
# makes chat_hours from it. The download is left in place.
# ---------------------------------------------------------------------------

CHAT_HEADER = ["日時", "チャット名", "プロジェクト"]
CHAT_NAME = re.compile(r"^claude_ai_chat_(\d{4}-\d{2})_messages(?: \(\d+\))?\.csv$")


def chat_summary(data):
    """(last 日時, rows) of a messages CSV, to tell which of two copies is newer."""
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
    if not rows or rows[0] != CHAT_HEADER:
        raise FormatChanged(f"chat messages CSV header is {rows[0] if rows else 'empty'}, not {CHAT_HEADER}")
    body = [r for r in rows[1:] if r]
    return (max((r[0] for r in body), default=""), len(body))


def collect_chat_messages():
    downloads = Path.home() / "Downloads"
    found = {}
    for p in downloads.glob("claude_ai_chat_*_messages*.csv"):
        m = CHAT_NAME.match(p.name)
        if m and (m.group(1) not in found or p.stat().st_mtime > found[m.group(1)].stat().st_mtime):
            found[m.group(1)] = p   # the newest download of each month
    out_dir = DATA / "chat-messages"
    copied = []
    for month, src in sorted(found.items()):
        data = src.read_bytes()
        new = chat_summary(data)
        dst = out_dir / f"{month}.csv"
        if dst.exists():
            old_bytes = dst.read_bytes()
            if old_bytes == data:
                continue
            if chat_summary(old_bytes) > new:   # the copy is newer (e.g. from the other PC)
                continue
        out_dir.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        copied.append(f"{month} ({new[1]} messages)")
    return f"chat messages: {len(found)} month(s) in Downloads, copied {', '.join(copied) or 'none'}"


# Printed as is; update_dashboard.py and CLAUDE.md P-1 turn it into the notice for
# the operator. "Stale" = this month's CSV is not in Downloads, or its last
# message is before the last dashboard update (data/dashboard-state.json).
CHAT_STALE_NOTE = "note: chat-messages-stale"


def chat_freshness():
    month = datetime.now(JST).strftime("%Y-%m")
    downloads = Path.home() / "Downloads"
    files = [p for p in downloads.glob(f"claude_ai_chat_{month}_messages*.csv") if CHAT_NAME.match(p.name)]
    if not files:
        return f"{CHAT_STALE_NOTE} (no {month} CSV in Downloads)"
    last_msg = chat_summary(max(files, key=lambda p: p.stat().st_mtime).read_bytes())[0]   # "YYYY-MM-DD HH:MM"
    try:
        with open(DATA / "dashboard-state.json", encoding="utf-8") as h:
            written = json.load(h).get("written_at", "")
    except (OSError, ValueError):
        written = ""
    last_update = written[:16].replace("T", " ")   # JST, same form as the CSV
    if last_update and last_msg < last_update:
        return f"{CHAT_STALE_NOTE} (last message {last_msg} is before the last update {last_update})"
    return f"chat messages: {month} CSV is current (last message {last_msg})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limits", action="store_true", help="plan limits only")
    a = ap.parse_args()
    DATA.mkdir(exist_ok=True)
    try:
        print(collect_limits())
        print(collect_limit_hits())
        if not a.limits:
            print(collect_sessions())
            print(collect_chat_messages())
            print(chat_freshness())
    except FormatChanged as e:
        print(f"claude-usage: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
