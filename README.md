# Claude-Usage

Claude の使用状況を、このPCと出張PCで記録し、ダッシュボード（claude.ai の Artifact）にまとめる。

- ダッシュボード: https://claude.ai/artifact/L1mTyJU4X8joE8CiqP3FZF （private。共有は Artifact の画面の Share から）
- 始めた日: 2026-12-01

## 何を記録するか

| 記録 | 元 | ファイル |
|---|---|---|
| 制限の割合（アカウント全体。5時間の枠・週の枠） | `poll.py` が10分ごとに Claude Code にたずねる（`get_usage`。質問は送らないのでトークンは使わない） | `data/<PC名>-live.jsonl`（値が変わったときだけ1行足す） |
| 制限の割合（同上。補助） | Claude Code が `~/.claude.json` の `cachedUsageUtilization` に残す、最後に取ってきた値。応答のたびには更新されない（2026-12-01 実測: 13時台に使っていても 09:57 の値のまま） | `data/<PC名>.jsonl`（取ってきた時刻が新しいときだけ1行足す） |
| 作業の内訳（セッションのタイトル、プロジェクト、1時間ごとのトークンと稼働時間 `active_min` = 応答があった5分枠の数×5） | Claude Code の会話の記録（`~/.claude/projects/`）と、デスクトップアプリの Cowork の会話の記録（`%LOCALAPPDATA%\Claude-Data\…\local-agent-mode-sessions\`） | `data/<PC名>-sessions.jsonl`（会話の記録が消えても、要約は残す） |
| チャットの稼働時間（チャット×1時間の送信数と `active_min` = 送信があった5分枠の数×5） | 運用者がダウンロードフォルダに置く `claude_ai_chat_YYYY-MM_messages.csv`（1行が1件の送信。列は 日時・チャット名・プロジェクト。BOM 付き UTF-8。運用者が月ごとに用意する）。`collect.py` が写し、`build.py` が `out/chat_hours.csv` を作る | `data/chat-messages/YYYY-MM.csv`（月ごと。もう1台の写しより新しいときだけ置き換える。ダウンロードしたファイルは消さない） |

会話の中身は記録しない。アカウントの ID は、ハッシュの先頭8文字だけを記録する（2台で別のアカウントの値が混ざっていないかを見るため）。

## いつ記録するか

- **10分ごと**: タスク「Claude-Usage poll」が `poll.py` を流す（窓は出ない）。登録は Library の `setup.cmd task`。最後の結果は `%LOCALAPPDATA%\pc-setup\claude-usage-poll.txt`。失敗していたら、ログオン時の窓に `Claude-Usage poll` の行が出る
- **ログオン時**: Library の `tools/pc-setup` のログオン時の検査が `collect.py` を流す（workspace.md R14）。失敗したら、ログオン時の窓に `Claude-Usage collect` の行が出る
- **デスクトップのショートカット「使用量を更新」**: `update_dashboard.py` が、pull・記録（`poll.py`・`collect.py`）・CSV（`build.py`）・`data/` のコミットを行い、結果（行数、いまの割合）を窓に出す。**ダッシュボードは更新しない**（VS Code で「集計して」と頼む）。普通に起動した Claude Code には Artifact の道具が出てこないため（2026-12-01 実測）。ショートカットは Library の `setup.cmd` が各PCに作る。記録は `%LOCALAPPDATA%\pc-setup\claude-usage-update.log`
- **「集計して」と頼んだとき**: Claude Code（VS Code、またはデスクトップアプリの Code タブ）が、`CLAUDE.md` の P-1 の手順で記録し、ダッシュボードを更新する。デスクトップアプリのふつうのチャットは手元のファイルを読めないので、頼めない

## 塞がっていない穴

- **制限の割合は、PCが起きている間の10分ごとにしか取れない。** スリープ中・電源を切っている間の値は無い。枠ごとの最大値は、取れた中での最大で、最大で10分ぶん低く出ることがある。問い合わせ自体は割合を使わない（2026-12-01 実測: 20回続けても 5時間の枠・週の枠とも変わらず、返事の使用量は 0。これを受けて30分から10分にした）（2026-12-01、13:39 の 85% は、この仕組みを入れる前に抜けた）
- **`get_usage` は Claude Code の内部の取り決め**（説明に「試験的。形が変わることがある」）。`poll.py` は Claude Code の本体を VS Code の拡張の中から探す（無ければデスクトップアプリの中）。拡張の更新で動かなくなったら、ログオン時の窓に出る
- ステータスライン（`statusLine`）は、VS Code の拡張では呼ばれない（2026-12-01、記録が一度もできなかった。拡張の画面にはプラグインの状態の行しか無い）。使わない
- デスクトップアプリが手元に残す割合は、上限に当たったときのエラーのログ（`%LOCALAPPDATA%\Claude\Logs\claude.ai-web.log`）だけ（2026-12-01 に探した）。`collect.py` がこれを `data/<PC名>-hits.jsonl` に記録する（その時点の全部の枠の割合が入る。100% を超えることがある）
- **`get_usage`・`cachedUsageUtilization`・デスクトップアプリのログ・Cowork の記録は、どれも公開されていない形式。** アプリの更新で項目が変わると取れなくなる。`collect.py` は、要る項目が無ければ止まる（終了コード 2）
- **デスクトップアプリのチャットのトークン数は、手元に記録が無い。** チャットの一覧は、チャットの「過去のチャットの検索」で取れるが、プロジェクトの外のチャットだけで、時刻は最終更新だけ（2026-12-01 に確かめた）。まだダッシュボードに入れていない
- **トークン数から制限の割合は計算できない**（重みが公開されていない）。ダッシュボードは、割合の増え方を同じ区間の稼働時間で作業へ割り当てた**推定**を出す（2026-12-01 運用者の決定）。稼働の記録が無い区間の増加は「未割り当て」。稼働時間の重みと、実際の消費の重みは同じではない（チャット1分と Code 1分の消費は違う）ので、推定は目安
- Claude Code は古い会話の記録を消す（既定で30日。未確認）。消える前に記録された要約だけが残る

## 使い方

```
python poll.py             今の制限の割合を Claude Code にたずねて記録する（タスクが10分ごとに流す）
python collect.py          記録する（手元に残る割合、上限到達、セッションの要約）
python collect.py --limits 制限の割合だけ
python build.py            data/ の全PCの分を合わせ、out/limits.csv と out/activity.csv を作る
```

Python は標準の機能だけで動く（workspace.md R14）。`out/` は作り直せるので git に入れない。

## ダッシュボードの書き手

ページ（見た目・グラフ・表）とチャットの一覧（`chats`）は、デスクトップアプリ（claude.ai）のチャットが持つ。データ `limits`・`activity` は、このリポジトリ（Claude Code）が書く（`CLAUDE.md` P-3、2026-12-01）。

- チャットへの指示の正本は `docs/chat-instructions.md`。claude.ai のプロジェクトの指示には、その写しを貼る。正本を直したら貼り直す
- `data/dashboard-state.json` は、Claude Code が最後に書いたデータの版。集計のときに見比べ、ほかの誰かが書き換えていたら止まる
- ページの最初の版は、git の履歴にある（`dashboard/index.html`、`c93aa17` まで）
