"""「使用量を更新」: P-1 のうち手元でできる分を1回で行い、結果を窓に出す（README.md）。

デスクトップのショートカット（Library の setup.cmd が作る）から起動する。

  python -I update_dashboard.py              いつもの使い方（最後に結果の窓を出す）
  python -I update_dashboard.py --no-dialog  窓を出さずに結果を表示する（試験用）

  P-1 1   git pull --ff-only
  P-1 2   poll.py、collect.py
  P-1 3   build.py
  P-1 9   data/ だけをコミットする（P-2）。push はしない

ダッシュボードの更新（P-1 の 4〜8）はしない。VS Code で「集計して」と頼む。
理由: Claude Code を普通に起動すると Artifact の道具が出てこない（VS Code やデスクトップ
アプリから起動したときだけ出る。2026-12-01 実測）。起動元を偽って使うことはしない（運用者の判断）。
"""
import argparse
import csv
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
PC = os.environ.get("COMPUTERNAME", "unknown-pc")
JST = timezone(timedelta(hours=9))
LOG = Path(os.environ.get("LOCALAPPDATA", str(Path.home())), "pc-setup", "claude-usage-update.log")
TITLE = "使用量を更新"


class Stop(Exception):
    """手順の途中で止まる。文は窓にそのまま出す。"""


def now():
    return datetime.now(JST).isoformat(timespec="seconds")


def log(text):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8", newline="\n") as h:
        h.write(f"{now()} {text}\n")
    print(text, flush=True)


def run(args, timeout=300):
    r = subprocess.run(args, cwd=ROOT, capture_output=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", errors="replace").strip()


def step(name, args):
    log(f"-- {name}")
    code, out = run(args)
    if out:
        log(out)
    if code != 0:
        raise Stop(f"{name} が失敗しました（終了コード {code}）。\n{out.splitlines()[-1] if out else ''}")
    return out


def csv_rows(path):
    with open(path, encoding="utf-8", newline="") as h:
        return sum(1 for _ in csv.reader(h)) - 1


def latest_pct():
    """out/limits.csv の、枠ごとのいちばん新しい値。"""
    last = {}
    with open(OUT / "limits.csv", encoding="utf-8", newline="") as h:
        for r in csv.DictReader(h):
            if r["window"] not in last or r["fetched_at"] >= last[r["window"]]["fetched_at"]:
                last[r["window"]] = r
    return last


def commit():
    run(["git", "add", "data/"])
    code, _ = run(["git", "diff", "--cached", "--quiet"])
    if code == 0:
        return "変更なし"
    msg = f"data: {now()[:16].replace('T', ' ')} の記録（{PC}）。ショートカットから\n\nCo-Authored-By: Claude <noreply@anthropic.com>"
    code, out = run(["git", "commit", "-q", "-m", msg])
    if code != 0:
        raise Stop(f"コミットできませんでした。\n{out[-300:]}")
    _, h = run(["git", "log", "--oneline", "-1"])
    return h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-dialog", action="store_true")
    a = ap.parse_args()
    # the console is cp932: show what it cannot as "?", never stop on it
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    log(f"== {TITLE}（{PC}）")
    ok = False
    try:
        step("git pull", ["git", "pull", "--ff-only"])
        step("poll.py", [sys.executable, "-I", "poll.py"])
        collected = step("collect.py", [sys.executable, "-I", "collect.py"])
        chat_note = ("\n\nブックマークレットで今月分を出してから集計すると、チャットの割り当てが正確になります。"
                     if "note: chat-messages-stale" in collected else "")
        step("build.py", [sys.executable, "-I", "build.py"])
        head = commit()
        pct = latest_pct()
        p5, p7 = pct.get("five_hour", {}), pct.get("seven_day", {})
        ok = True
        text = (f"記録は済み。ダッシュボードの更新は VS Code で（「集計して」と頼む）。\n\n"
                f"制限の割合 limits.csv: {csv_rows(OUT / 'limits.csv')} 行\n"
                f"作業 activity.csv: {csv_rows(OUT / 'activity.csv')} 行\n"
                f"チャットの稼働時間 chat_hours.csv: {csv_rows(OUT / 'chat_hours.csv')} 行\n\n"
                f"いまの割合: 5時間の枠 {p5.get('pct', '?')}%（{p5.get('fetched_at', '?')[11:16]} 取得）、"
                f"週の枠 {p7.get('pct', '?')}%\n\n"
                f"コミット: {head}（push はしていません）"
                f"{chat_note}")
    except Stop as e:
        text = f"失敗しました。\n\n{e}\n\n記録: {LOG}"
    except Exception as e:  # noqa: BLE001 - 何が起きても窓で知らせる
        text = f"失敗しました（想定していないエラー）。\n\n{type(e).__name__}: {e}\n\n記録: {LOG}"
    log(("OK " if ok else "NG ") + text.replace("\n", " / "))
    if a.no_dialog:
        print(text)
    else:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x40 if ok else 0x10)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
