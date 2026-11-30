# 開発ルール

## 担当

| 担当 | 範囲 | フォルダ |
|---|---|---|
| BE | Flask アプリ（ルーティング、入力の受け付け、`render_template()` の呼び出し、エラー処理、起動とデプロイ）、解析、OCI のアドバイス付与、JSON の生成 | `backend/`、`docs/backend/`、`archive/backend/` |
| FE | 画面の部品（`build_report.py`、テンプレート、CSS・JS）、画面確認用のダミーデータとツール | `frontend/`、`docs/frontend/`、`archive/frontend/` |
| 共通 | JSON 仕様、サンプル、README、依存パッケージ、GitHub の設定 | `docs/api/`、`docs/project/`、`shared/`、`README.md`、`CONTRIBUTING.md`、`requirements.txt`、`.github/` |

BE と FE の取り決め（変えるときは相談）:

1. JSON の形式: `docs/api/ai-input-format.md`
2. 変換関数: `build_report(records: list[dict]) -> dict`
3. テンプレートのファイル名と引数: `index.html`、`error.html`（`error_code`、`error_title`、`error_message`）、`result_manyhands.html`

## 基本

- 方式は GitHub Flow（main と作業用ブランチだけ）。
- main は常に動く状態に保つ。**main への直接 push は禁止**（ブランチ保護）。
- 変更はすべて「ブランチ → PR → マージ」。自分の担当フォルダだけの変更でも PR を出す。

## ブランチ

- 1つの目的につき、1つのブランチと1つの PR。
- 1〜3日で終わる大きさにする。大きくなりそうなら分ける。
- 最新の main から切り、マージしたら削除する。
- 名前は `<種類>/<担当>-<内容>`
  - 種類: `feature`、`fix`、`refactor`、`docs`、`chore`
  - 担当: `be`、`fe`、`shared`
  - 例: `feature/be-ron-acceptance`、`fix/fe-dora-display`、`docs/shared-add-score-field`

## PR

- タイトルの先頭に `[BE]`、`[FE]`、`[共通]` のどれかを付ける。
- 本文に、目的、変更内容、確認方法を書く。画面を変えたときはスクリーンショットも付ける。
- マージは「Squash and merge」。
- BE と FE の両方にかかわる変更は、PR を分ける（下の「JSON 仕様を変えるとき」）。

## レビュー

| 変更範囲 | PR | 他の人の承認 |
|---|---|---|
| 自分の担当フォルダだけ | 出す | 不要（自分でマージしてよい） |
| 相手の担当フォルダを含む | 出す | 相手の担当（運用ルール） |
| 共通 | 出す | 相手の担当（CODEOWNERS で強制） |

- 自分の担当の中でも、JSON の出力や読み取り、`build_report()` の呼び方、テンプレートの引数に影響する変更は、相手に一声かける。
- 大きな変更や判断に迷う変更は、任意でレビューを頼んでよい。

## JSON 仕様を変えるとき

1. **仕様の PR**: `docs/api/ai-input-format.md` と `shared/samples/` を更新し、BE と FE の両方で合意する。
2. **BE の PR**: 新しい項目を出力する。
3. **FE の PR**: 新しい項目を画面に表示する。

- 項目の追加は後方互換にする（FE は知らない項目を無視し、BE は既存の項目を消さない）。
- 項目の削除や名前の変更は、事前に相談する。

## コミットとマージ前の確認

- コミットメッセージは日本語でよい。1つのコミットに1つの変更。例: 「ロン時の受け入れ計算を修正」
- **秘密情報はコミットしない**（OCI の OCID、`.env`、認証情報）。
- マージ前に確認する。
  - BE: `cd backend && python -m unittest discover tests`
  - FE: `python frontend/tools/preview.py` でダミーの画面を確認。テンプレートや `build_report.py` を変えたときは、BE の Flask でも表示を確かめる。
