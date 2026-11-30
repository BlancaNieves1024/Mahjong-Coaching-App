# frontend/（FE 担当）

麻雀牌譜検討アプリの**画面の部品**です。Flask アプリは持たず、BE の `backend/app.py`（Flask）から呼ばれます。

```
ブラウザ ──牌譜URL──▶ backend/app.py（Flask）                 [BE]
                         ├ 解析して JSON を作る               [BE]
                         ├ build_report(JSON) を呼ぶ          → frontend/build_report.py [FE]
                         └ render_template() で HTML を返す   → frontend/templates/      [FE]
ブラウザ ◀──HTML──┘
```

## ファイル

| パス | 内容 |
|---|---|
| `build_report.py` | JSON（ai-input-format）→ 画面表示用データ。検査で不正があれば `ValueError`（BE 側で 400 になる） |
| `templates/index.html` | 入力画面。フォームは `/analyze` に `POST`（`input_data` / `file` / `seat`、`enctype="multipart/form-data"`） |
| `templates/result_manyhands.html` | 結果画面 |
| `templates/error.html` | エラー画面（引数 `error_code`、`error_title`、`error_message`） |
| `static/` | CSS・JS（必要になったら置く。Flask の static_folder はここを指している） |
| `data/dummy_backend_response.json` | ダミーのバックエンド返り値（Akochan の実出力から作成。半荘・6局・63局面） |
| `data/sample_render_data.json` | 画面に渡すデータのサンプル（テンプレートだけを触るとき用） |
| `tools/preview.py` | 画面の確認用ツール（本番では使わない） |

## BE との取り決め

変えるときは BE と相談します（[CONTRIBUTING.md](../CONTRIBUTING.md)）。

1. JSON の形式: [docs/api/ai-input-format.md](../docs/api/ai-input-format.md)
2. 変換関数: `build_report(records: list[dict]) -> dict`（戻り値の中身は FE が決めてよい）
3. テンプレートのファイル名と引数（上の表）

## 画面を確かめる（BE を起動しない）

リポジトリのルートで実行します。

```
pip install -r requirements.txt                # 初回のみ
python frontend/tools/preview.py               # ダミー（半荘・6局・63局面）
```

`frontend/preview_out/result.html` をブラウザで開きます（`index.html`、`error.html` も書き出されます。Git 管理外）。

別の JSON を使うとき:

```
python frontend/tools/preview.py shared/samples/ai_input_sample_east1.json
python frontend/tools/preview.py <JSON> -o out.html
```

ワースト5なのに `commentary` が空の局面には、仮の文が入ります。

### ダミーで期待する表示

| 見る場所 | 期待する表示 |
|---|---|
| 目次 | 東1局、東1局 1本場、東1局 2本場、東2局、東2局 1本場、東2局 2本場（6局） |
| メタデータ | 局数 6／局面数 63／AI一致率 33/63 = 52.381%／注意局面 17/63／AIアドバイス 期待値差の大きい順にワースト5 |
| AIアドバイス欄 | ワースト1 東2局 15巡目（3.07621）、2 東2局 5巡目、3 東2局 1本場 6巡目、4 東1局 2本場 3巡目、5 東1局 2本場 4巡目 |
| 受け入れ（待ち牌） | 打牌・鳴き→打牌の行動の後ろに「(テンパイ / 受け入れ3枚: 4萬×3)」のように出る |
| ドラ | 各局の見出しの下に、ドラ表示牌とドラ。東1局 2本場は5巡目に「カンでドラが増えました」 |
| 局の見出しの下 | 場風・自風・オタ風、4人の点数と親 |
| 局面の見出しのマーク | ワースト5は ⚠️、それ以外の注意局面（期待値差 0.15 以上）は 😕 |
| 東1局 2本場 0巡目 | 「期待値差を算出できませんでした」 |
| 各局面の手牌の下 | 4人の河（1段に6枚）。他家は河の下に副露 |

## ダミーを作り直す

BE の `build_ai_input.py` を使います（リポジトリのルートで実行。実行時には使いません）。

```
python backend/build_ai_input.py <AkochanのレポートHTML> frontend/data/dummy_backend_response.json --lines
```

元のレポート HTML にはプレイヤー名（対局の ID）が含まれるため、リポジトリには入れていません。手元のファイルを指定してください。

## BE と組み合わせて確かめる

BE の Flask を起動します（手順は [backend/README.md](../backend/README.md)）。テンプレートや `build_report.py` を変えたときは、こちらでも表示を確かめてください。

```
cd backend
python app.py          # http://127.0.0.1:8080/
```

## 旧版

- FE v2 の Flask アプリ（`apps/v2/app.py`）とツールは [archive/frontend/](../archive/frontend/) にあります。統合時に、画面の処理は `build_report.py` へ、Flask の処理は `backend/app.py` へ振り分けました。
- v1・試作（prototypes）も同じ場所にあります。
- 統合前の FE リポジトリのタグは `frontend/archive/before-reorg`、`frontend/v2-flat-json` として残しています。
