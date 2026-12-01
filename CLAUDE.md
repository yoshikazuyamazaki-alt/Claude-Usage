# Claude-Usage

何をするかと塞がっていない穴は `README.md`。ワークスペースの規約（Library の `conventions/`）に従う。

ダッシュボード: https://claude.ai/artifact/L1mTyJU4X8joE8CiqP3FZF （Artifact の型「Data」。中身はその Artifact のデータベースにある）

## P-1. 「集計して」と頼まれたら

1. `git pull --ff-only`（もう1台の `data/` を取り込む）。進めないときは止まって運用者に伝える
2. `python -I collect.py`。終了コード 2 は、アプリの形式が変わったということ。推測で直さず、何が見つからなかったかを伝える
3. `python -I build.py`
4. `out/limits.csv` と `out/activity.csv` を、ダッシュボードの Artifact に asset として上げる（1ファイルずつ、別の呼び出しで）
5. ダッシュボードのデータベースの `datasets/limits` と `datasets/activity` を読み、`source.url` を新しい `/_blob/<id>` に、`updated` を `{at: 今の時刻, by: "collect.py / build.py（<PC名>）"}` に `update` する（読んだ `version` を `if_version` に渡す）
6. 前の asset を消す（`datasets` から参照されなくなったものだけ）
7. `data/users/me/check` と `runs` を読み、ページが落ちていないかを確かめる
8. `data/` の変更だけをコミットする（P-2）。push は運用者が行う
9. 最新の割合と、前の集計から変わった点を一言で伝える

理由: ログオン時の検査は記録しかできない。Artifact は Claude のセッションからしか更新できないため（2026-12-01）。

## P-2. `data/` のコミットは、毎回の承認を待たない

P-1 の手順の中での `data/*.jsonl` のコミットは、承認を待たずに行う（2026-12-01 運用者）。ほかのファイルのコミットは、いつも通り先に見せる（operator.md）。

理由: 毎回承認を待つと、「集計して」が1回で終わらない。`data/` は集計の結果だけで、コードではない。

## P-3. ダッシュボードのページを直すとき

ページ（データベースの `files/index.html`）は、Artifact の画面で人が直すことがある。直す前に Artifact から読み直し、`dashboard/index.html` の写しを正本にしない。直したら `dashboard/index.html` も同じにしてコミットする。
