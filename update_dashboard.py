"""「使用量を更新」: CLAUDE.md の P-1 を1回で行い、結果を窓に出す（README.md）。

デスクトップのショートカット（Library の setup.cmd が作る）から起動する。

  python -I update_dashboard.py              いつもの使い方（最後に結果の窓を出す）
  python -I update_dashboard.py --no-dialog  窓を出さずに結果を表示する（試験用）

決まった手順はこのスクリプトが行い、Claude Code（非対話）には Artifact への書き込み
（P-1 の 4〜8）だけを頼む。Claude Code に許すのは Artifact・ArtifactData・ToolSearch
と、out/ の CSV を読むことだけで、シェルと git は許さない。

  P-1 1   git pull --ff-only
  P-1 2   poll.py、collect.py
  P-1 3   build.py
  P-1 4-8 Claude Code: 版の見比べ、CSV を上げる、datasets を更新、前の asset を消す、検査を読む
  P-1 6   data/dashboard-state.json に新しい版を記録する（このスクリプト）
  P-1 9   data/ だけをコミットする（P-2）。push はしない
"""
import argparse
import csv
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "out"
STATE = DATA / "dashboard-state.json"
PC = os.environ.get("COMPUTERNAME", "unknown-pc")
JST = timezone(timedelta(hours=9))
LOG = Path(os.environ.get("LOCALAPPDATA", str(Path.home())), "pc-setup", "claude-usage-update.log")
TITLE = "使用量を更新"
MODEL = "sonnet"        # 手順が決まった仕事なので、軽いモデルで足りる
MAX_TURNS = "30"
TIMEOUT_SEC = 600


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
    out = (r.stdout + r.stderr).decode("utf-8", errors="replace").strip()
    return r.returncode, out


def step(name, args):
    log(f"-- {name}")
    code, out = run(args)
    if out:
        log(out)
    if code != 0:
        raise Stop(f"{name} が失敗しました（終了コード {code}）。\n{out.splitlines()[-1] if out else ''}")
    return out


def find_cli():
    spec = importlib.util.spec_from_file_location("poll", ROOT / "poll.py")
    poll = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(poll)
    return poll.find_cli()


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


PROMPT = """デスクトップのショートカット「使用量を更新」からの非対話の実行です。質問はできません。
Claude-Usage の CLAUDE.md の P-1 のうち、手順 4・5・6（データベースの更新まで）・7・8 だけを行ってください。
手順 1〜3、6 の版の記録、9 は、あなたのあとでこのプログラムが行います。シェルと git は使えません。

- ダッシュボード: {url}
- 期待する版: limits={v_limits}、activity={v_activity}（data/dashboard-state.json の記録）
- 上げるファイル: {limits_csv} と {activity_csv}
- updated に書く値: {{"at": "{at}", "by": "collect.py / build.py（{pc}）"}}

手順:
1. ArtifactData（ToolSearch で読み込む）で collection "datasets" を list する。limits か activity の version が期待と違えば、何も書かずに終える（ok=false、reason にどちらが何版だったか）
2. 2つの CSV を、Artifact の publish（url、asset: true、file_path）で1つずつ上げる
3. ArtifactData の batch で、datasets/limits と datasets/activity を update する。data は {{"source": {{"url": 新しい /_blob/<id>}}, "updated": 上の値}}。if_version は 1. で読んだ version
4. 1. で読んだ前の source.url の asset を、Artifact の delete（url と path に asset の id）で消す。消せなくても続ける
5. ArtifactData で collection "data/users/me" の "check" と "runs" を get する（無くてもよい）

ページ（collection "files"）、"dash"、datasets/chats には触らない。

最後の行に、次の形の1行だけを書く（JSON。改行しない）:
RESULT {{"ok": true, "reason": "", "limits_version": 書いたあとの版, "activity_version": 書いたあとの版, "deleted_assets": 消した数, "check": "check の status か none", "runs": "runs があればその要約、無ければ none"}}
"""


def ask_claude(state):
    cli = find_cli()
    prompt = PROMPT.format(url=state["artifact"], v_limits=state["datasets"]["limits"],
                           v_activity=state["datasets"]["activity"],
                           limits_csv=OUT / "limits.csv", activity_csv=OUT / "activity.csv",
                           at=now(), pc=PC)
    args = [cli, "-p", prompt, "--output-format", "json", "--model", MODEL, "--max-turns", MAX_TURNS,
            # auto: the upload of a local file needs approval; in dontAsk and default
            # it is refused without a person (2026-12-01, measured). auto lets the
            # built-in check approve it, as in a VS Code session in auto mode.
            "--permission-mode", "auto",
            "--allowedTools", "Artifact", "ArtifactData", "ToolSearch", "Read(out/**)",
            "--disallowedTools", "Bash", "Edit", "Write", "WebFetch", "WebSearch"]
    log(f"-- Claude Code（{MODEL}、非対話）にダッシュボードの更新を頼む")
    r = subprocess.run(args, cwd=ROOT, capture_output=True, timeout=TIMEOUT_SEC,
                       stdin=subprocess.DEVNULL)
    raw = r.stdout.decode("utf-8", errors="replace")
    log(raw[-4000:] if raw else "(標準出力なし)")
    if r.stderr:
        log(r.stderr.decode("utf-8", errors="replace")[-2000:])
    try:
        res = json.loads(raw)
    except ValueError:
        raise Stop(f"Claude Code の出力を読めませんでした（終了コード {r.returncode}）。")
    if res.get("is_error"):
        raise Stop(f"Claude Code がエラーで終わりました: {res.get('subtype')} {str(res.get('result'))[:300]}")
    m = re.search(r"RESULT\s+(\{.*\})\s*$", res.get("result") or "", re.S)
    if not m:
        raise Stop("Claude Code の答えに RESULT の行がありませんでした。")
    try:
        result = json.loads(m.group(1))
    except ValueError:
        raise Stop("Claude Code の RESULT の行を読めませんでした。")
    result["_turns"] = res.get("num_turns")
    return result


def record_state(state, result):
    state = dict(state)
    state["datasets"] = {"limits": int(result["limits_version"]), "activity": int(result["activity_version"])}
    state["written_at"] = now()
    state["written_by"] = PC
    with open(STATE, "w", encoding="utf-8", newline="\n") as h:
        h.write(json.dumps(state, ensure_ascii=False, indent=2) + "\n")


def commit():
    run(["git", "add", "data/"])
    code, _ = run(["git", "diff", "--cached", "--quiet"])
    if code == 0:
        return "変更なし"
    msg = f"data: {now()[:16].replace('T', ' ')} の集計（{PC}）。ショートカットから\n\nCo-Authored-By: Claude <noreply@anthropic.com>"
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
    ok, text = False, ""
    try:
        step("git pull", ["git", "pull", "--ff-only"])
        step("poll.py", [sys.executable, "-I", "poll.py"])
        step("collect.py", [sys.executable, "-I", "collect.py"])
        step("build.py", [sys.executable, "-I", "build.py"])
        with open(STATE, encoding="utf-8") as h:
            state = json.load(h)
        result = ask_claude(state)
        if not result.get("ok"):
            raise Stop(f"ダッシュボードは更新していません。\n理由: {result.get('reason')}")
        record_state(state, result)
        head = commit()
        pct = latest_pct()
        p5, p7 = pct.get("five_hour", {}), pct.get("seven_day", {})
        ok = True
        text = (f"ダッシュボードを更新しました。\n\n"
                f"制限の割合 limits: {csv_rows(OUT / 'limits.csv')} 行（版 {result['limits_version']}）\n"
                f"作業 activity: {csv_rows(OUT / 'activity.csv')} 行（版 {result['activity_version']}）\n"
                f"前のファイルの削除: {result.get('deleted_assets')} 件\n"
                f"ページの検査: {result.get('check')}　不具合の記録: {result.get('runs')}\n\n"
                f"いまの割合: 5時間の枠 {p5.get('pct', '?')}%（{p5.get('fetched_at', '?')[11:16]} 取得）、"
                f"週の枠 {p7.get('pct', '?')}%\n\n"
                f"コミット: {head}（push はしていません）")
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
