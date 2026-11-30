"""
画面の確認用ツール（FE 担当。本番では使わない）

BE の Flask を起動せずに、ダミーの JSON から結果画面の HTML を書き出す。
Jinja2 だけで動く（テンプレートは Flask 固有の機能を使っていない）。

使い方（リポジトリのルートで実行）:
    python frontend/tools/preview.py                                   # ダミー（半荘・6局・63局面）
    python frontend/tools/preview.py shared/samples/ai_input_sample_east1.json
    python frontend/tools/preview.py <JSON> -o out.html

書き出し先（省略時）: frontend/preview_out/
    result.html  結果画面
    index.html   入力画面（フォームの送信先は BE の Flask なので、ここでは送信できない）
    error.html   エラー画面（400 の例）
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frontend.build_report import VALID_TILES, build_report, normalize_backend_response  # noqa: E402
from backend.advice_targets import worst_ranks  # noqa: E402

TEMPLATES = ROOT / "frontend" / "templates"
DEFAULT_INPUT = ROOT / "frontend" / "data" / "dummy_backend_response.json"
DEFAULT_OUT_DIR = ROOT / "frontend" / "preview_out"


def fill_dummy_commentary(records: list[dict]) -> None:
    """ワースト5なのに commentary が空の局面に、仮の文を入れる（FE v2 のダミーと同じ動き）"""
    ranks = worst_ranks([(rec.get("decision") or {}).get("loss") for rec in records])
    for i, rec in enumerate(records):
        if i in ranks and rec.get("commentary") is None:
            rec["commentary"] = "（プレビュー用の仮の文）ここにAIからのコメントが入ります。"


def main() -> int:
    parser = argparse.ArgumentParser(description="ダミーの JSON から結果画面の HTML を書き出す")
    parser.add_argument("input", nargs="?", default=str(DEFAULT_INPUT), help="ai-input-format の JSON ファイル")
    parser.add_argument("-o", "--output", help="結果画面の書き出し先（省略時は frontend/preview_out/result.html）")
    args = parser.parse_args()

    with open(args.input, encoding="utf-8") as f:
        records = normalize_backend_response(json.load(f))   # 不正なら ValueError（BE の Flask では 400 になる）
    fill_dummy_commentary(records)
    report = build_report(records)

    env = Environment(loader=FileSystemLoader(str(TEMPLATES)), autoescape=select_autoescape(["html"]))
    out = Path(args.output) if args.output else DEFAULT_OUT_DIR / "result.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(env.get_template("result_manyhands.html").render(valid_tiles=VALID_TILES, **report), encoding="utf-8")

    if not args.output:
        (DEFAULT_OUT_DIR / "index.html").write_text(env.get_template("index.html").render(), encoding="utf-8")
        (DEFAULT_OUT_DIR / "error.html").write_text(env.get_template("error.html").render(
            error_code="400", error_title="不正なリクエストです",
            error_message="送信されたデータに誤りがあるか、処理できない形式のリクエストです。"), encoding="utf-8")

    print(f"{len(records)}局面 → {out}")
    for name, value in report["meta_items"]:
        print(f"  {name}: {value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
