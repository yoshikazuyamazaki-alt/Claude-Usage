# Claude-Usage

Claude の使用状況を、このPCと出張PCで記録し、ダッシュボード（claude.ai の Artifact）にまとめる。

- ダッシュボード: https://claude.ai/artifact/L1mTyJU4X8joE8CiqP3FZF （private。共有は Artifact の画面の Share から）
- 始めた日: 2026-12-01

## 何を記録するか

| 記録 | 元 | ファイル |
|---|---|---|
| 制限の割合（アカウント全体。5時間の枠・週の枠など） | Claude Code が `~/.claude.json` の `cachedUsageUtilization` に残す、最後に取ってきた値 | `data/<PC名>.jsonl`（取ってきた時刻が新しいときだけ1行足す） |
| 作業の内訳（セッションのタイトル、プロジェクト、1時間ごとのトークン） | Claude Code の会話の記録（`~/.claude/projects/`）と、デスクトップアプリの Cowork の会話の記録（`%LOCALAPPDATA%\Claude-Data\…\local-agent-mode-sessions\`） | `data/<PC名>-sessions.jsonl`（会話の記録が消えても、要約は残す） |

会話の中身は記録しない。アカウントの ID は、ハッシュの先頭8文字だけを記録する（2台で別のアカウントの値が混ざっていないかを見るため）。

## いつ記録するか

- **ログオン時**: Library の `tools/pc-setup` のログオン時の検査が `collect.py` を流す（workspace.md R14）。失敗したら、ログオン時の窓に `Claude-Usage collect` の行が出る
- **「集計して」と頼んだとき**: Claude Code（VS Code、またはデスクトップアプリの Code タブ）が、`CLAUDE.md` の P-1 の手順で記録し、ダッシュボードを更新する。デスクトップアプリのふつうのチャットは手元のファイルを読めないので、頼めない

## 塞がっていない穴

- **制限の割合は、Claude Code が値を取ってきたときにしか新しくならない。** Claude Code を使っていない時間帯の値は無い。ログオン時に読んだ値が、前の日のものであることもある（取ってきた時刻を記録しているので、新しい値と取り違えはしない）
- **`cachedUsageUtilization` も Cowork の記録も、公開されていない形式。** アプリの更新で項目が変わると取れなくなる。`collect.py` は、要る項目が無ければ止まる（終了コード 2）
- **デスクトップアプリのチャットのトークン数は、手元に記録が無い。** チャットの一覧は、チャットの「過去のチャットの検索」で取れるが、プロジェクトの外のチャットだけで、時刻は最終更新だけ（2026-12-01 に確かめた）。まだダッシュボードに入れていない
- **トークン数から制限の割合は計算できない**（重みが公開されていない）。ダッシュボードは、5時間の枠ごとに、割合とその時間の作業を並べるだけ
- Claude Code は古い会話の記録を消す（既定で30日。未確認）。消える前に記録された要約だけが残る

## 使い方

```
python collect.py          記録する（制限の割合と、セッションの要約）
python collect.py --limits 制限の割合だけ
python build.py            data/ の全PCの分を合わせ、out/limits.csv と out/activity.csv を作る
```

Python は標準の機能だけで動く（workspace.md R14）。`out/` は作り直せるので git に入れない。

`dashboard/index.html` はダッシュボードのページの最初の版。ページは Artifact の側で直されることがあるので、直すときは Artifact から読み直す（`CLAUDE.md` P-3）。
