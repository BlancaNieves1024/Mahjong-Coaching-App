# Mahjong-Coaching-App

麻雀 AI コーチングアプリ（若手技術分科会）。天鳳の牌譜を Akochan（mjai-reviewer）で解析し、期待値差の大きい局面に OCI Generative AI のアドバイスを付けて、結果画面に表示します。

BE（kr813/Mahjong-Coaching2）と FE（BlancaNieves1024/Mahjong-Coaching_Frontend）を統合したリポジトリです。両方のコミット履歴を残しています。

## 構成

凡例: **[BE]** BE 担当 ／ **[FE]** FE 担当 ／ **[共通]** 変更するときは両担当で合意

```
Mahjong-Coaching-App/
├── README.md                    [共通]
├── CONTRIBUTING.md              [共通] 開発ルール（ブランチ・PR・レビュー）
├── requirements.txt             [共通] BE・FE 共通の依存パッケージ
├── .github/CODEOWNERS           [共通]
├── backend/                     [BE] Flask アプリと、牌譜の解析から JSON の生成まで
├── frontend/                    [FE] 画面の部品（build_report.py・テンプレート）。Flask は持たない
├── docs/
│   ├── api/ai-input-format.md   [共通] BE と FE の JSON 仕様
│   ├── project/                 [共通] 進捗報告、WBS、構成案と開発ルール
│   ├── backend/                 [BE] 詳細仕様書
│   └── frontend/                [FE] 画面キャプチャ
├── shared/samples/              [共通] 仕様どおりのサンプル JSON、牌譜 URL
└── archive/                     統合前の旧ファイル（backend/・frontend/）
```

処理の流れ:

```
ブラウザ ──牌譜URL──▶ backend/app.py（Flask）                 [BE]
                         ├ 解析して JSON を作る               [BE]
                         ├ build_report(JSON) を呼ぶ          → frontend/build_report.py [FE]
                         └ render_template() で HTML を返す   → frontend/templates/      [FE]
ブラウザ ◀──HTML──┘
```

## 起動

前提: Python 3.10 以上、Akochan 解析サーバー（mjai-reviewer）が起動していること（既定 `http://localhost:8000`）。詳しくは [backend/README.md](backend/README.md)。

```
pip install -r requirements.txt     # リポジトリのルートで（初回のみ）
cd backend
python app.py                       # http://127.0.0.1:8080/
```

## テスト・確認

```
cd backend && python -m unittest discover tests     # BE
python frontend/tools/preview.py                     # FE（ルートで。BE を起動せずに結果画面を書き出す）
```

## 開発ルール

[CONTRIBUTING.md](CONTRIBUTING.md) を参照してください。main への直接 push はできません。ブランチを切って PR を出します。

## リンク

- JSON 仕様: [docs/api/ai-input-format.md](docs/api/ai-input-format.md)
- BE: [backend/README.md](backend/README.md)
- FE: [frontend/README.md](frontend/README.md)
- 統合時の構成案と開発ルール: [docs/project/統合リポジトリ_構成案と開発ルール.md](docs/project/統合リポジトリ_構成案と開発ルール.md)
