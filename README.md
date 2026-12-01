# Claude-Usage

Claude の使用状況を、このPCと出張PCで記録し、ダッシュボード（claude.ai の Artifact）にまとめる。

- ダッシュボード: https://claude.ai/artifact/L1mTyJU4X8joE8CiqP3FZF （private。共有は Artifact の画面の Share から）
- 始めた日: 2026-12-01

## 何を記録するか

| 記録 | 元 | ファイル |
|---|---|---|
| 制限の割合（アカウント全体。5時間の枠・週の枠） | `poll.py` が30分ごとに Claude Code にたずねる（`get_usage`。質問は送らないのでトークンは使わない） | `data/<PC名>-live.jsonl`（値が変わったときだけ1行足す） |
| 制限の割合（同上。補助） | Claude Code が `~/.claude.json` の `cachedUsageUtilization` に残す、最後に取ってきた値。応答のたびには更新されない（2026-12-01 実測: 13時台に使っていても 09:57 の値のまま） | `data/<PC名>.jsonl`（取ってきた時刻が新しいときだけ1行足す） |
| 作業の内訳（セッションのタイトル、プロジェクト、1時間ごとのトークン） | Claude Code の会話の記録（`~/.claude/projects/`）と、デスクトップアプリの Cowork の会話の記録（`%LOCALAPPDATA%\Claude-Data\…\local-agent-mode-sessions\`） | `data/<PC名>-sessions.jsonl`（会話の記録が消えても、要約は残す） |

会話の中身は記録しない。アカウントの ID は、ハッシュの先頭8文字だけを記録する（2台で別のアカウントの値が混ざっていないかを見るため）。

## いつ記録するか

- **30分ごと**: タスク「Claude-Usage poll」が `poll.py` を流す（窓は出ない）。登録は Library の `setup.cmd task`。最後の結果は `%LOCALAPPDATA%\pc-setup\claude-usage-poll.txt`。失敗していたら、ログオン時の窓に `Claude-Usage poll` の行が出る
- **ログオン時**: Library の `tools/pc-setup` のログオン時の検査が `collect.py` を流す（workspace.md R14）。失敗したら、ログオン時の窓に `Claude-Usage collect` の行が出る
- **デスクトップのショートカット「使用量を更新」**: `update_dashboard.py` が `CLAUDE.md` の P-1 を1回で行い、結果（成功・失敗、上げた行数、いまの割合）を窓に出す。ショートカットは Library の `setup.cmd` が各PCに作る。記録は `%LOCALAPPDATA%\pc-setup\claude-usage-update.log`
  - 決まった手順（pull、記録、CSV、版の記録、コミット）はスクリプトが行い、非対話の Claude Code（sonnet）にはダッシュボードへの書き込みだけを頼む。許すのは Artifact・ArtifactData・ToolSearch と `out/` を読むことだけで、シェル・git・編集は禁じる
  - 権限のモードは **auto**。手元のファイルを Artifact に上げるには承認が要り、`dontAsk` と既定のモードでは人がいないので断られた（2026-12-01 実測）。auto では、組み込みの判定が承認する（VS Code の auto モードの会話と同じ）
  - 1回で約40秒。Claude Code を1回動かすので、制限の割合を少し使う
- **「集計して」と頼んだとき**: Claude Code（VS Code、またはデスクトップアプリの Code タブ）が、`CLAUDE.md` の P-1 の手順で記録し、ダッシュボードを更新する。デスクトップアプリのふつうのチャットは手元のファイルを読めないので、頼めない

## 塞がっていない穴

- **制限の割合は、PCが起きている間の30分ごとにしか取れない。** スリープ中・電源を切っている間の値は無い。枠ごとの最大値は、取れた中での最大で、最大で30分ぶん低く出ることがある（2026-12-01、13:39 の 85% は、この仕組みを入れる前に抜けた）
- **`get_usage` は Claude Code の内部の取り決め**（説明に「試験的。形が変わることがある」）。`poll.py` は Claude Code の本体を VS Code の拡張の中から探す（無ければデスクトップアプリの中）。拡張の更新で動かなくなったら、ログオン時の窓に出る
- ステータスライン（`statusLine`）は、VS Code の拡張では呼ばれない（2026-12-01、記録が一度もできなかった。拡張の画面にはプラグインの状態の行しか無い）。使わない
- デスクトップアプリが手元に残す割合は、上限に当たったときのエラーのログ（`%LOCALAPPDATA%\Claude\Logs\claude.ai-web.log`）だけ（2026-12-01 に探した）。`collect.py` がこれを `data/<PC名>-hits.jsonl` に記録する（その時点の全部の枠の割合が入る。100% を超えることがある）
- **`get_usage`・`cachedUsageUtilization`・デスクトップアプリのログ・Cowork の記録は、どれも公開されていない形式。** アプリの更新で項目が変わると取れなくなる。`collect.py` は、要る項目が無ければ止まる（終了コード 2）
- **デスクトップアプリのチャットのトークン数は、手元に記録が無い。** チャットの一覧は、チャットの「過去のチャットの検索」で取れるが、プロジェクトの外のチャットだけで、時刻は最終更新だけ（2026-12-01 に確かめた）。まだダッシュボードに入れていない
- **トークン数から制限の割合は計算できない**（重みが公開されていない）。ダッシュボードは、5時間の枠ごとに、割合とその時間の作業を並べるだけ
- Claude Code は古い会話の記録を消す（既定で30日。未確認）。消える前に記録された要約だけが残る

## 使い方

```
python poll.py             今の制限の割合を Claude Code にたずねて記録する（タスクが30分ごとに流す）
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
