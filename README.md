# Claude-Usage

Claude の使用状況を、このPCと出張PCで記録し、ダッシュボード（claude.ai の Artifact）にまとめる。

- ダッシュボード: https://claude.ai/artifact/L1mTyJU4X8joE8CiqP3FZF （private。共有は Artifact の画面の Share から）
- 始めた日: 2026-12-01

## 何を記録するか

| 記録 | 元 | ファイル |
|---|---|---|
| 制限の割合（アカウント全体。5時間の枠・週の枠） | Claude Code のステータスラインに渡される `rate_limits`（応答のたびに更新される）。`statusline.py` が記録する | `data/<PC名>-live.jsonl`（値が変わったときだけ1行足す） |
| 制限の割合（同上。補助） | Claude Code が `~/.claude.json` の `cachedUsageUtilization` に残す、最後に取ってきた値。応答のたびには更新されない（2026-12-01 実測: 13時台に使っていても 09:57 の値のまま） | `data/<PC名>.jsonl`（取ってきた時刻が新しいときだけ1行足す） |
| 作業の内訳（セッションのタイトル、プロジェクト、1時間ごとのトークン） | Claude Code の会話の記録（`~/.claude/projects/`）と、デスクトップアプリの Cowork の会話の記録（`%LOCALAPPDATA%\Claude-Data\…\local-agent-mode-sessions\`） | `data/<PC名>-sessions.jsonl`（会話の記録が消えても、要約は残す） |

会話の中身は記録しない。アカウントの ID は、ハッシュの先頭8文字だけを記録する（2台で別のアカウントの値が混ざっていないかを見るため）。

## いつ記録するか

- **ログオン時**: Library の `tools/pc-setup` のログオン時の検査が `collect.py` を流す（workspace.md R14）。失敗したら、ログオン時の窓に `Claude-Usage collect` の行が出る
- **「集計して」と頼んだとき**: Claude Code（VS Code、またはデスクトップアプリの Code タブ）が、`CLAUDE.md` の P-1 の手順で記録し、ダッシュボードを更新する。デスクトップアプリのふつうのチャットは手元のファイルを読めないので、頼めない

## 塞がっていない穴

- **制限の割合は、Claude Code が応答した時刻にしか取れない。** チャットだけを使っている時間帯の値は無い。枠ごとの最大値は、取れた中での最大で、リセット直前の値とは限らない（2026-12-01、13:39 の 85% がこれで抜けた）
- **ステータスラインを登録する設定**（`~/.claude/settings.json` の `statusLine`）は git の外にあり、PCごとに手で足す。VS Code の拡張で動くかは未確認（2026-12-01 に、このPCで試し始めた）
- デスクトップアプリが手元に残す割合は、上限に当たったときのエラーのログ（`%LOCALAPPDATA%\Claude\Logs\claude.ai-web.log`）だけ（2026-12-01 に探した）。`collect.py` がこれを `data/<PC名>-hits.jsonl` に記録する（その時点の全部の枠の割合が入る。100% を超えることがある）
- **`rate_limits`・`cachedUsageUtilization`・Cowork の記録は、どれも公開されていない形式。** アプリの更新で項目が変わると取れなくなる。`collect.py` は、要る項目が無ければ止まる（終了コード 2）
- **デスクトップアプリのチャットのトークン数は、手元に記録が無い。** チャットの一覧は、チャットの「過去のチャットの検索」で取れるが、プロジェクトの外のチャットだけで、時刻は最終更新だけ（2026-12-01 に確かめた）。まだダッシュボードに入れていない
- **トークン数から制限の割合は計算できない**（重みが公開されていない）。ダッシュボードは、5時間の枠ごとに、割合とその時間の作業を並べるだけ
- Claude Code は古い会話の記録を消す（既定で30日。未確認）。消える前に記録された要約だけが残る

## 使い方

```
python collect.py          記録する（制限の割合と、セッションの要約）
python collect.py --limits 制限の割合だけ
python build.py            data/ の全PCの分を合わせ、out/limits.csv と out/activity.csv を作る
```

ステータスラインの登録（PCごと。`~/.claude/settings.json` に足す。パスはそのPCのもの）:

```json
"statusLine": {"type": "command", "command": "python -I \"C:/Users/<ユーザー>/Desktop/ISC/Claude Workspace/Project/Claude-Usage/statusline.py\""}
```

Python は標準の機能だけで動く（workspace.md R14）。`out/` は作り直せるので git に入れない。

## ダッシュボードの書き手

ページ（見た目・グラフ・表）とチャットの一覧（`chats`）は、デスクトップアプリ（claude.ai）のチャットが持つ。データ `limits`・`activity` は、このリポジトリ（Claude Code）が書く（`CLAUDE.md` P-3、2026-12-01）。

- チャットへの指示の正本は `docs/chat-instructions.md`。claude.ai のプロジェクトの指示には、その写しを貼る。正本を直したら貼り直す
- `data/dashboard-state.json` は、Claude Code が最後に書いたデータの版。集計のときに見比べ、ほかの誰かが書き換えていたら止まる
- ページの最初の版は、git の履歴にある（`dashboard/index.html`、`c93aa17` まで）
