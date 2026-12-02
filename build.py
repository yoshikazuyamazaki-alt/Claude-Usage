"""Merge data/*.jsonl from every PC into the dashboard's files (see README.md).

  python build.py     writes out/limits.csv, out/activity.csv and out/chat_hours.csv

limits.csv    one row per plan-limit snapshot and window (5h, 7d, ...), duplicates
              from the two PCs removed (same account, same fetch time)
activity.csv  one row per session and hour (JST): what was worked on and its tokens
"""
import csv
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "out"
JST = timezone(timedelta(hours=9))


def read_jsonl(path):
    with open(path, encoding="utf-8") as h:
        return [json.loads(line) for line in h if line.strip()]


def jst(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(JST).isoformat(timespec="minutes")


def write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as h:
        w = csv.writer(h, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def main():
    OUT.mkdir(exist_ok=True)
    limit_files = [p for p in sorted(DATA.glob("*.jsonl")) if not p.stem.endswith(("-sessions", "-live", "-hits"))]
    session_files = sorted(DATA.glob("*-sessions.jsonl"))
    live_files = sorted(DATA.glob("*-live.jsonl"))
    hit_files = sorted(DATA.glob("*-hits.jsonl"))

    snaps = {}
    accounts = set()
    for p in limit_files:
        for r in read_jsonl(p):
            snaps.setdefault((r["account"], r["fetched_ms"]), r)
            accounts.add(r["account"])
    if len(accounts) > 1:
        print(f"warning: snapshots from {len(accounts)} accounts: {sorted(accounts)}", file=sys.stderr)
    limits = []
    for (_acc, _ms), r in sorted(snaps.items(), key=lambda kv: kv[0][1]):
        for name, w in sorted(r["windows"].items()):
            # a window that has not started yet has no reset time (pct 0, seen
            # 2026-12-02 at logon); poll.py skips those too
            if not w["resets_at"]:
                continue
            limits.append([jst(r["fetched_at"]), name, w["pct"], jst(w["resets_at"]), r["pc"], "cache"])
    # poll records (poll.py, every 10 minutes on each PC). Both PCs read the same
    # account, so a value that repeats the previous one for its window is dropped
    live = sorted((r for p in live_files for r in read_jsonl(p)), key=lambda r: r["at"])
    prev = {}
    for r in live:
        for name, w in sorted(r["windows"].items()):
            key = (w["pct"], w["resets_at"])
            if prev.get(name) == key:
                continue
            prev[name] = key
            limits.append([jst(r["at"]), name, w["pct"], jst(w["resets_at"]), r["pc"], "live"])
    # limit hits the desktop app logged (collect.py): the same account, so the
    # two PCs can log the same hit; keep one per time and window
    seen_hits = set()
    for p in hit_files:
        for r in read_jsonl(p):
            for name, w in sorted(r["windows"].items()):
                k = (r["at"][:16], name)
                if k not in seen_hits:
                    seen_hits.add(k)
                    limits.append([jst(r["at"]), name, w["pct"], jst(w["resets_at"]), r["pc"], "hit"])
    limits.sort(key=lambda row: (row[0], row[1]))
    write_csv(OUT / "limits.csv", ["fetched_at", "window", "pct", "resets_at", "pc", "kind"], limits)

    activity = []
    for p in session_files:
        for s in read_jsonl(p):
            for hour, h in s["hours"].items():
                i, o, cc, cr, n = h[:5]
                active = h[5] if len(h) > 5 else ""   # rows kept from before active_min have none
                activity.append([hour + ":00+09:00", s["pc"], s["source"], s["project"], s["title"], s["session"],
                                 i, o, cc, cr, i + o + cc + cr, n, active])
    activity.sort(key=lambda r: (r[0], r[1], r[5]))
    write_csv(OUT / "activity.csv",
              ["hour", "pc", "source", "project", "title", "session",
               "input", "output", "cache_create", "cache_read", "total", "requests", "active_min"], activity)

    # chat_hours: one row per chat and hour, from data/chat-messages/*.csv (one row
    # per message sent; 日時 is JST to the minute). active_min = 5-minute slots
    # (00-04, 05-09, ...) with a message, x 5
    chats = {}
    msg_files = sorted((DATA / "chat-messages").glob("*.csv"))
    for p in msg_files:
        with open(p, encoding="utf-8-sig", newline="") as h:
            for r in csv.DictReader(h):
                t = datetime.strptime(r["日時"], "%Y-%m-%d %H:%M")
                key = (t.strftime("%Y-%m-%dT%H:00+09:00"), r["チャット名"], r["プロジェクト"])
                c = chats.setdefault(key, {"sends": 0, "slots": set()})
                c["sends"] += 1
                c["slots"].add(t.minute // 5)
    chat_hours = [[hour, title, project, c["sends"], len(c["slots"]) * 5]
                  for (hour, title, project), c in sorted(chats.items())]
    write_csv(OUT / "chat_hours.csv", ["hour", "title", "project", "sends", "active_min"], chat_hours)

    print(f"chat_hours.csv: {len(chat_hours)} rows from {len(msg_files)} month(s); "
          f"limits.csv: {len(limits)} rows from {len(snaps)} snapshots and {len(live_files)} live file(s); "
          f"activity.csv: {len(activity)} rows from {len(session_files)} PC(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
