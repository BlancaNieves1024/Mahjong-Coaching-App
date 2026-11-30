"""
AIアドバイス（commentary）を付ける局面の選び方。

pipeline.py（アドバイスを付ける側）と frontend/build_report.py（⚠️マークを付ける側）の
両方から使うため、ここで1か所だけ定義する。
"""

from __future__ import annotations

ADVICE_WORST_N = 5


def worst_ranks(losses: list[float | None], n: int = ADVICE_WORST_N) -> dict[int, int]:
    """期待値差のリスト → {局面の番号: ワースト順位(1〜n)}。null・0 は対象外。同じ値なら先の局面が上位"""
    scored = [(i, abs(l)) for i, l in enumerate(losses) if l is not None and abs(l) > 0]
    scored.sort(key=lambda x: -x[1])
    return {i: rank for rank, (i, _) in enumerate(scored[:n], start=1)}
