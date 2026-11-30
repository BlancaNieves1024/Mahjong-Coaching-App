"""
画面（result_manyhands.html）に渡すデータを作るモジュール（FE 担当）

backend/app.py（BE 担当の Flask アプリ）から次のように呼ばれる。

    records = pipeline.run_analysis(...)          # BE: ai-input-format の局面リスト
    report = build_report(records)                # FE: 画面表示用の辞書
    render_template("result_manyhands.html", valid_tiles=VALID_TILES, **report)

BE と FE の取り決め:
  - 入力: docs/api/ai-input-format.md の局面リスト（list[dict]）
  - 出力: result_manyhands.html が読む辞書（中身は FE が決める。テンプレートと対になる）
  - 検査で不正が見つかったら ValueError（BE 側で 400 にする）

統合時のマージ（2026-11）:
  FE の apps/v2/app.py（aa95f24）と BE の backend/build_report.py（3dbde92）を関数ごとに比べて統合した。
  - FE から: ドラ・場風・点数表・他家の副露（dora_view / wind_roles / seat_view / other_melds_view）、
             受け入れ情報の検査（parse_acceptance）、河の見出しの席情報、カンでドラが増えた局面の表示
  - BE から: 行動の一致判定（is_same_action。鳴きの with_tiles は順不同で比べる）、
             局面数 0 のときの一致率の扱い、受け入れ情報の整数チェック（shanten / max_count）
  - ワースト5の選び方（worst_ranks）は BE の backend/advice_targets.py に一本化した
"""

from __future__ import annotations

import re
from typing import Any

from backend.advice_targets import ADVICE_WORST_N, worst_ranks

# =============================================================================
# バックエンドから渡されるJSON（入力JSON仕様 ai-input-format.md と同じ形式）
# -----------------------------------------------------------------------------
# 返り値は「入力JSONの commentary 欄に、AIのアドバイスを入れたもの」。入力JSONと形式の差はない。
# 1局面 = 1オブジェクト。複数巡目・複数局は配列で渡す（局面が1件なら単独のオブジェクトでも可）。
#
#   {
#     "meta":        { "kyoku": "東1局", "honba": 0, ... },
#     "situation":   { "turn": 8, "trigger": "draw", "trigger_actor": "自分", "trigger_tile": "6p", ... },
#     "self":        { "hand_with_trigger_tile": [...], "melds": [...], ... },
#     "others":      ...  ← 画面では使わない（読まない）
#     "hidden_info": ...  ← 画面では使わない（読まない）
#     "decision":    { "player_choice": {...}, "ai_choice": {...}, "loss": 0.89, ... },
#     "commentary":  "AIのアドバイス文"
#   }
#
# 画面に出す情報は、下の表の項目だけをJSONから抽出する（extract 処理: entry_view / build_report）。
#
#   画面の情報          JSONの場所                                  備考
#   ------------------  ------------------------------------------  ------------------------------------------
#   局の見出し・目次    meta.kyoku （+ meta.honba）                  honba が1以上なら「東2局 1本場」と表示
#   巡目                situation.turn
#   手牌                self.hand_with_trigger_tile                 きっかけの牌（下記）を末尾に分けて表示
#   自摸/他家の打牌     situation.trigger / trigger_actor /          draw → 「自摸」
#                       trigger_tile                                 opponent_discard → 「上家打」「対面打」「下家打」
#                                                                    trigger が null → ツモ牌なし（鳴いた直後）
#   副露                self.melds                                  tiles / called / from（type は使わない）
#   各家の河            self.river / others.*.river                 tile / tsumogiri / riichi / called_by
#                       （others は shimocha・toimen・kamicha）      立直宣言牌は横向き、鳴かれた牌は薄く、ツモ切りは下線
#   プレイヤーの行動    decision.player_choice
#   AIの行動            decision.ai_choice
#   受け入れ（待ち牌）  decision.player_choice / ai_choice の acceptance   向聴の説明・受け入れ枚数・牌ごとの残り枚数。無ければ出さない
#   期待値差・注意局面  decision.loss                               絶対値が EV_WARNING_THRESHOLD 以上で注意
#   ドラ                meta.dora_indicators                        表示牌と、その次の牌（ドラ）。カンで増えた局面は局面にも表示
#   AIのアドバイス      commentary                                  期待値差の大きい局面ワースト ADVICE_WORST_N（5）件にだけ表示
#
#   読まない項目: situation.wall_remaining、self の wind / score / is_dealer、others の河以外、hidden_info、
#                 decision の candidates と各期待値、meta の engine / kyotaku
#                 （読まないので、中身が不正でも検査しない）
#
# 行動（player_choice / ai_choice）は {"type": ...} のオブジェクト
#   {"type": "discard", "tile": "6m"}                                   打牌（立直宣言つきは "riichi": true を足す）
#   {"type": "pon" | "chi", "with_tiles": ["c","c"], "then_discard": "9s"}   鳴き（then_discard は省略可）
#   {"type": "daiminkan" | "kakan" | "ankan", "tile": "w"}              カン（大明槓・加槓・暗槓）
#   {"type": "skip"} / {"type": "ron"} / {"type": "tsumo"} / {"type": "riichi"}
#
# 牌コードは mjai 表記のみ（天鳳形式の数字コードは受け付けない）
#   萬子 1m〜9m / 筒子 1p〜9p / 索子 1s〜9s / 赤5 5mr・5pr・5sr
#   字牌 e s w n（東南西北） p f c（白發中）   ← 's' は南、'p' は白

TILE_MAP = {
    '1m': '🀇', '2m': '🀈', '3m': '🀉', '4m': '🀊', '5m': '🀋', '6m': '🀌', '7m': '🀍', '8m': '🀎', '9m': '🀏',
    '5mr': '🀋', # 赤5萬
    '1p': '🀙', '2p': '🀚', '3p': '🀛', '4p': '🀜', '5p': '🀝', '6p': '🀞', '7p': '🀟', '8p': '🀠', '9p': '🀡',
    '5pr': '🀝', # 赤5筒
    '1s': '🀐', '2s': '🀑', '3s': '🀒', '4s': '🀓', '5s': '🀔', '6s': '🀕', '7s': '🀖', '8s': '🀗', '9s': '🀘',
    '5sr': '🀔', # 赤5索
    'e': '🀀', 's': '🀁', 'w': '🀂', 'n': '🀃',  # 東/南/西/北 ← 'south' のキーを 's_n' から 's' に修正
    'p': '🀆', 'f': '🀅', 'c': '🀄︎'        # 白/發/中   ← 'haku' のキーを 'h' から 'p' に修正
}
VALID_TILES = set(TILE_MAP)

# 期待値差（loss）がこの値以上の局面を「注意」にする（決定事項: 0.15）
EV_WARNING_THRESHOLD = 0.15
# 局面の見出しのマーク（ワースト5 / それ以外の注意局面）
MARK_WORST = "⚠️"
MARK_WARNING = "😕"
REPORT_TITLE = "牌譜検討"
AI_LABEL = "AI"                                              # 画面の「AI: 打 ○」の表示名
KYOKU_WINDS = "東南西北"

# situation.trigger の値
TRIGGER_KINDS = {"draw", "opponent_discard"}
TRIGGER_ACTORS = {"上家", "対面", "下家"}                    # opponent_discard のときの trigger_actor
# 行動（choice）の type
CHOICE_NO_ARG = {"skip", "ron", "tsumo", "riichi"}
CHOICE_KAN = {"daiminkan", "kakan", "ankan"}                 # {"type": ..., "tile": ...}
MELD_TYPES = {"chi", "pon", "daiminkan", "kakan", "ankan"}
MELD_FROM = {"上家", "対面", "下家"}
RIVER_OWNERS = (("self", "自分"), ("shimocha", "下家"), ("toimen", "対面"), ("kamicha", "上家"))   # 河の表示順
RIVER_PER_ROW = 6                                            # 河は1段に6枚
WIND_JA = {"east": "東", "south": "南", "west": "西", "north": "北"}   # self.wind / others.*.wind の表示
SEAT_ORDER = {"自分": 0, "下家": 1, "対面": 2, "上家": 3}      # 自分から見た席の並び（反時計回り）
SEAT_KEYS = {"shimocha": "下家", "toimen": "対面", "kamicha": "上家"}
CALLED_BY = {"自分", "下家", "対面", "上家"}


def is_tenhou_code(code):
    return isinstance(code, int) or (isinstance(code, str) and re.fullmatch(r"\d{2}", code) is not None)


def check_tile(code, path):
    """牌コード1つが mjai 表記か検査する。不正なら ValueError"""
    if isinstance(code, str) and code in VALID_TILES:
        return
    kind = "天鳳形式の数字コード" if is_tenhou_code(code) else "未定義の牌コード"
    raise ValueError(
        f"{path} = {code!r} は{kind}です。牌は 1m〜9m, 1p〜9p, 1s〜9s, 5mr/5pr/5sr, "
        f"e/s/w/n/p/f/c の形式で渡してください"
    )


def require_dict(parent, key, path):
    value = parent.get(key)
    if not isinstance(value, dict):
        raise ValueError(f"{path}.{key} がありません（オブジェクトで渡してください）")
    return value


def parse_acceptance(acc, path):
    """受け入れ情報（BEが行動に付ける）→ 画面用の辞書（検査つき）。無ければ None。不正なら ValueError

    {"shanten_desc": "一向聴", "remaining_count": 8, "details": [{"tile": "5m", "remaining": 4}, ...]}
    """
    if acc is None:
        return None
    if not isinstance(acc, dict):
        raise ValueError(f"{path} はオブジェクトにしてください: {acc!r}")
    for key in ("shanten", "max_count"):                       # BE の検査（画面では使わないが、型だけ確かめる）
        if acc.get(key) is not None and (not isinstance(acc[key], int) or isinstance(acc[key], bool)):
            raise ValueError(f"{path}.{key} は整数にしてください: {acc[key]!r}")
    if acc.get("tiles") is not None and not isinstance(acc["tiles"], list):
        raise ValueError(f"{path}.tiles は配列にしてください: {acc['tiles']!r}")
    desc, count, details = acc.get("shanten_desc"), acc.get("remaining_count"), acc.get("details") or []
    if desc is not None and not isinstance(desc, str):
        raise ValueError(f"{path}.shanten_desc は文字列にしてください: {desc!r}")
    if count is not None and (not isinstance(count, int) or isinstance(count, bool) or count < 0):
        raise ValueError(f"{path}.remaining_count は0以上の整数にしてください: {count!r}")
    if not isinstance(details, list):
        raise ValueError(f"{path}.details は配列にしてください: {details!r}")
    out_details = []
    for j, d in enumerate(details):
        if not isinstance(d, dict):
            raise ValueError(f"{path}.details[{j}] はオブジェクトにしてください: {d!r}")
        check_tile(d.get("tile"), f"{path}.details[{j}].tile")
        rem = d.get("remaining")
        if not isinstance(rem, int) or isinstance(rem, bool) or rem < 0:
            raise ValueError(f"{path}.details[{j}].remaining は0以上の整数にしてください: {rem!r}")
        out_details.append({"tile": d["tile"], "remaining": rem})
    return {"shanten_desc": desc, "remaining_count": count, "details": out_details}


def parse_choice(choice, path):
    """行動 → 画面用の辞書。受け入れ情報（acceptance）があれば付ける（行動の一致判定には使わない）"""
    out = parse_action(choice, path)
    if isinstance(choice, dict):
        acc = parse_acceptance(choice.get("acceptance"), f"{path}.acceptance")
        if acc:
            out["acceptance"] = acc
    return out


def parse_action(choice, path):
    """行動 {"type": ...} → 画面用の辞書（検査つき）。不正なら ValueError

    {"type":"discard","tile":"6m"} / {"type":"pon","with_tiles":["c","c"],"then_discard":"9s"} /
    {"type":"daiminkan","tile":"w"} / {"type":"skip"} など。then_discard は省略可。
    立直宣言つきの打牌は {"type":"discard","tile":"4s","riichi":true}。
    """
    if not isinstance(choice, dict) or "type" not in choice:
        raise ValueError(f'{path} は {{"type": ...}} のオブジェクトで渡してください: {choice!r}')
    kind = choice["type"]
    if kind == "discard":
        check_tile(choice.get("tile"), f"{path}.tile")
        out = {"type": "discard", "tile": choice["tile"]}
        riichi = choice.get("riichi")
        if riichi is not None and not isinstance(riichi, bool):
            raise ValueError(f"{path}.riichi は true / false にしてください: {riichi!r}")
        if riichi:
            out["riichi"] = True                                # 立直宣言つきの打牌
        return out
    if kind in CHOICE_KAN:
        check_tile(choice.get("tile"), f"{path}.tile")
        return {"type": kind, "tile": choice["tile"]}
    if kind in ("pon", "chi"):
        tiles = choice.get("with_tiles")
        if not isinstance(tiles, list) or len(tiles) != 2:
            raise ValueError(f"{path}.with_tiles は手牌の2枚の配列にしてください: {tiles!r}")
        for j, code in enumerate(tiles):
            check_tile(code, f"{path}.with_tiles[{j}]")
        out = {"type": kind, "with_tiles": list(tiles)}
        if choice.get("then_discard") is not None:
            check_tile(choice["then_discard"], f"{path}.then_discard")
            out["then_discard"] = choice["then_discard"]
        return out
    if kind in CHOICE_NO_ARG:
        return {"type": kind}
    raise ValueError(f"{path}.type = {kind!r} は不正です。"
                     f"discard / pon / chi / daiminkan / kakan / ankan / skip / ron / tsumo / riichi のどれかにしてください")


def validate_meld(meld, path):
    if not isinstance(meld, dict):
        raise ValueError(f"{path} がオブジェクトではありません")
    if meld.get("type") is not None and meld["type"] not in MELD_TYPES:      # type は任意（画面では使わない）
        raise ValueError(f"{path}.type は {sorted(MELD_TYPES)} のどれかにしてください: {meld['type']!r}")
    tiles = meld.get("tiles")
    if not isinstance(tiles, list) or not 3 <= len(tiles) <= 4:
        raise ValueError(f"{path}.tiles は3〜4枚の配列にしてください: {tiles!r}")
    for j, code in enumerate(tiles):
        check_tile(code, f"{path}.tiles[{j}]")
    if meld.get("called") is not None:
        check_tile(meld["called"], f"{path}.called")
    if meld.get("from") is not None and meld["from"] not in MELD_FROM:
        raise ValueError(f"{path}.from は {sorted(MELD_FROM)} のどれかにしてください: {meld['from']!r}")


def validate_river(river, path):
    """河（古い順の配列）。1枚ごとに {"tile", "tsumogiri", "riichi", "called_by"}。tile 以外は省略可"""
    if not isinstance(river, list):
        raise ValueError(f"{path} は配列にしてください: {river!r}")
    for j, item in enumerate(river):
        if not isinstance(item, dict):
            raise ValueError(f"{path}[{j}] がオブジェクトではありません: {item!r}")
        check_tile(item.get("tile"), f"{path}[{j}].tile")
        for key in ("tsumogiri", "riichi"):
            if item.get(key) is not None and not isinstance(item[key], bool):
                raise ValueError(f"{path}[{j}].{key} は true / false にしてください: {item[key]!r}")
        if item.get("called_by") is not None and item["called_by"] not in CALLED_BY:
            raise ValueError(f"{path}[{j}].called_by は {sorted(CALLED_BY)} か null にしてください: {item['called_by']!r}")


def validate_record(rec, i):
    """局面1件のうち、画面で使う項目を検査する。不正なら ValueError"""
    path = f"[{i}]"
    if not isinstance(rec, dict):
        raise ValueError(f"{path} がオブジェクトではありません")

    # --- meta: 局 ---
    meta = require_dict(rec, "meta", path)
    if not isinstance(meta.get("kyoku"), str) or not meta["kyoku"].strip():
        raise ValueError(f"{path}.meta.kyoku は空でない文字列にしてください: {meta.get('kyoku')!r}")
    honba = meta.get("honba")
    if honba is not None and (not isinstance(honba, int) or isinstance(honba, bool) or honba < 0):
        raise ValueError(f"{path}.meta.honba は0以上の整数にしてください: {honba!r}")

    # --- situation: 巡目ときっかけ ---
    sit = require_dict(rec, "situation", path)
    if not isinstance(sit.get("turn"), int) or isinstance(sit["turn"], bool):
        raise ValueError(f"{path}.situation.turn は整数にしてください: {sit.get('turn')!r}")
    for key in ("trigger", "trigger_tile"):
        if key not in sit:
            raise ValueError(f"{path}.situation に必須キー '{key}' がありません（ツモ牌なしの局面は null）")
    trigger = sit["trigger"]
    if trigger is None:                                        # 鳴いた直後など、ツモ牌・他家の打牌がない局面
        if sit["trigger_tile"] is not None:
            raise ValueError(f"{path}.situation.trigger が null のとき、trigger_tile も null にしてください")
    else:
        if trigger not in TRIGGER_KINDS:
            raise ValueError(f"{path}.situation.trigger は {sorted(TRIGGER_KINDS)} か null にしてください: {trigger!r}")
        check_tile(sit["trigger_tile"], f"{path}.situation.trigger_tile")
        if trigger == "opponent_discard" and sit.get("trigger_actor") not in TRIGGER_ACTORS:
            raise ValueError(f"{path}.situation.trigger_actor は {sorted(TRIGGER_ACTORS)} のどれかにしてください: "
                             f"{sit.get('trigger_actor')!r}")

    # --- self: 手牌・副露 ---
    me = require_dict(rec, "self", path)
    hand = me.get("hand_with_trigger_tile")
    if not isinstance(hand, list) or not 2 <= len(hand) <= 14:
        raise ValueError(f"{path}.self.hand_with_trigger_tile は2〜14枚の配列にしてください: {hand!r}")
    for j, code in enumerate(hand):
        check_tile(code, f"{path}.self.hand_with_trigger_tile[{j}]")
    if trigger is not None and sit["trigger_tile"] not in hand:
        raise ValueError(f"{path}.situation.trigger_tile = {sit['trigger_tile']!r} が "
                         f"self.hand_with_trigger_tile に含まれていません")
    melds = me.get("melds", [])
    if not isinstance(melds, list):
        raise ValueError(f"{path}.self.melds は配列にしてください: {melds!r}")
    for j, meld in enumerate(melds):
        validate_meld(meld, f"{path}.self.melds[{j}]")

    # --- 河（任意。あれば検査して、画面に出す） ---
    for owner, _ in RIVER_OWNERS:
        holder = me if owner == "self" else (rec.get("others") or {}).get(owner)
        if isinstance(holder, dict) and holder.get("river") is not None:
            validate_river(holder["river"], f"{path}.{'self' if owner == 'self' else 'others.' + owner}.river")

    # --- decision: 行動と期待値差 ---
    dec = require_dict(rec, "decision", path)
    parse_choice(dec.get("player_choice"), f"{path}.decision.player_choice")
    parse_choice(dec.get("ai_choice"), f"{path}.decision.ai_choice")
    if "loss" not in dec:
        raise ValueError(f"{path}.decision に必須キー 'loss' がありません")
    loss = dec["loss"]
    if loss is not None and (not isinstance(loss, (int, float)) or isinstance(loss, bool)):
        raise ValueError(f"{path}.decision.loss は数値か null にしてください: {loss!r}")

    # --- commentary ---
    if rec.get("commentary") is not None and not isinstance(rec["commentary"], str):
        raise ValueError(f"{path}.commentary は文字列か null にしてください: {rec['commentary']!r}")


def normalize_backend_response(obj):
    """バックエンドの返り値 → 局面のリスト（検査つき）。単独のオブジェクトはリストにする"""
    records = [obj] if isinstance(obj, dict) else obj
    if not isinstance(records, list) or not records:
        raise ValueError("バックエンドの返り値が、局面のオブジェクト（またはそのリスト）ではありません")
    for i, rec in enumerate(records):
        validate_record(rec, i)
    return records


# -----------------------------------------------------------------------------
# バックエンドの返り値 → 画面に渡す report の作成（ここで、画面に必要な項目だけを抽出する）
# -----------------------------------------------------------------------------
def kyoku_title(meta):
    """meta → 局の表示名。『東1局』、本場があれば『東2局 1本場』"""
    honba = meta.get("honba") or 0
    return meta["kyoku"].strip() + (f" {honba}本場" if honba else "")


def kyoku_anchor(title, fallback):
    """『東2局 1本場』→ 'kyoku-1-1'（目次のアンカー kyoku-<局の番号>-<本場> 用）"""
    m = re.match(rf"^([{KYOKU_WINDS}])(\d)局", title)
    idx = KYOKU_WINDS.index(m.group(1)) * 4 + int(m.group(2)) - 1 if m else fallback
    honba = re.search(r"(\d+)本場", title)
    return f"kyoku-{idx}-{honba.group(1) if honba else 0}"


def meld_view(m):
    """副露 → 表示用の牌リスト。鳴いた牌だけ横向き(rotated)にする（位置は from で決まる。type は使わない）

    加槓（kakan）は、元のポン3枚のうち鳴いた牌の上に、加えた牌（tiles の最後の1枚）を重ねて表示する。
    """
    tiles = list(m.get("tiles", []))
    called, src = m.get("called"), m.get("from")
    added = None
    if m.get("type") == "kakan" and len(tiles) == 4 and called in tiles[:3]:
        added, tiles = tiles[3], tiles[:3]
    pos = None
    if called in tiles and src:
        pos = {"上家": 0, "対面": 1, "下家": len(tiles) - 1}.get(src)     # チーは常に上家から → 先頭が鳴いた牌
    if pos is None:
        return {"from": src, "tiles": [{"code": t, "rotated": False, "added": None} for t in tiles + ([added] if added else [])]}
    rest = list(tiles)
    rest.remove(called)
    ordered = rest[:pos] + [called] + rest[pos:]
    return {"from": src,
            "tiles": [{"code": t, "rotated": i == pos, "added": added if i == pos else None} for i, t in enumerate(ordered)]}


def relative_from(owner_label, src):
    """他家の副露の from（自分から見た席）→ その家から見た席（上家・対面・下家）"""
    if owner_label not in SEAT_ORDER or src not in SEAT_ORDER:
        return None
    return {1: "下家", 2: "対面", 3: "上家"}.get((SEAT_ORDER[src] - SEAT_ORDER[owner_label]) % 4)


def seat_view(holder, label):
    """席の情報（風・点数・親）。JSONに無い項目は None（画面に出さない）"""
    wind = holder.get("wind") if isinstance(holder, dict) else None
    score = holder.get("score") if isinstance(holder, dict) else None
    return {"label": label,
            "wind": WIND_JA.get(wind),
            "score": score if isinstance(score, int) and not isinstance(score, bool) else None,
            "is_dealer": bool(holder.get("is_dealer")) if isinstance(holder, dict) else False}


def other_melds_view(holder, label):
    """他家の副露 → 表示用（鳴いた牌を横向きにする。向きはその家から見た出し元で決める）"""
    out = []
    for m in holder.get("melds") or []:
        if not isinstance(m, dict) or not isinstance(m.get("tiles"), list):
            continue
        out.append(meld_view({**m, "from": relative_from(label, m.get("from"))}))
    return out


def dora_of(indicator):
    """ドラ表示牌 → ドラ。数牌は 9 の次が 1、風牌は 東→南→西→北→東、三元牌は 白→發→中→白。赤5は 5 として扱う"""
    if not isinstance(indicator, str):
        return None
    code = indicator[:2] if indicator.endswith("r") else indicator
    if len(code) == 2 and code[0] in "123456789" and code[1] in "mps":
        return f"{int(code[0]) % 9 + 1}{code[1]}"
    for cycle in ("eswn", "pfc"):
        if code in cycle:
            return cycle[(cycle.index(code) + 1) % len(cycle)]
    return None


def dora_view(meta):
    """meta.dora_indicators → [{indicator, dora}]。牌コードとして正しくないものは出さない"""
    out = []
    for ind in meta.get("dora_indicators") or []:
        if isinstance(ind, str) and ind in VALID_TILES:
            out.append({"indicator": ind, "dora": dora_of(ind)})
    return out


def wind_roles(rec):
    """場風・自風・オタ風。場風は meta.kyoku の先頭（東1局 → 東）、自風は self.wind"""
    round_wind = rec["meta"]["kyoku"].strip()[:1]
    seat_wind = WIND_JA.get(rec["self"].get("wind"))
    if round_wind not in KYOKU_WINDS or seat_wind is None:
        return None
    ota = [w for w in KYOKU_WINDS if w not in (round_wind, seat_wind)]
    return {"round": round_wind, "seat": seat_wind, "ota": ota, "double": round_wind == seat_wind}


def river_note(tile):
    """河の牌1枚に付ける説明（マウスを重ねたときに出る）"""
    parts = []
    if tile.get("riichi"):
        parts.append("立直宣言牌")
    if tile.get("tsumogiri"):
        parts.append("ツモ切り")
    if tile.get("called_by"):
        parts.append(f'{tile["called_by"]}に鳴かれた')
    return "・".join(parts)


def rivers_view(rec):
    """4人の河 → 表示用。1段に RIVER_PER_ROW 枚。河が無い人は出さない"""
    out = []
    for owner, label in RIVER_OWNERS:
        holder = rec["self"] if owner == "self" else (rec.get("others") or {}).get(owner)
        river = holder.get("river") if isinstance(holder, dict) else None
        if river is None:
            continue
        tiles = []
        for r in river:
            t = {"code": r["tile"], "tsumogiri": bool(r.get("tsumogiri")), "riichi": bool(r.get("riichi")),
                 "called_by": r.get("called_by")}
            t["note"] = river_note(t)
            tiles.append(t)
        out.append({"owner": owner, "label": f"{label}の河", "count": len(tiles),
                    "seat": seat_view(holder, label),
                    "melds": [] if owner == "self" else other_melds_view(holder, label),   # 自分の副露は手牌の右に出している
                    "riichi": bool(holder.get("riichi")) if owner != "self" else False,
                    "rows": [tiles[i:i + RIVER_PER_ROW] for i in range(0, len(tiles), RIVER_PER_ROW)]})
    return out


def is_same_action(a1, a2):
    """プレイヤーとAIの行動が同じか（BE 版）。受け入れ情報（acceptance）は比べない。
    鳴きの with_tiles は順不同で比べる（["5m", "5mr"] と ["5mr", "5m"] は同じ）"""
    if a1.get("type") != a2.get("type"):
        return False
    if a1.get("type") == "discard":
        return a1.get("tile") == a2.get("tile") and bool(a1.get("riichi")) == bool(a2.get("riichi"))
    if a1.get("type") in ("pon", "chi"):
        return (
            sorted(a1.get("with_tiles", [])) == sorted(a2.get("with_tiles", []))
            and a1.get("then_discard") == a2.get("then_discard")
        )
    if a1.get("type") in CHOICE_KAN:
        return a1.get("tile") == a2.get("tile")
    return True


def entry_view(rec, threshold, worst_rank=None):
    """局面1件（新形式）→ 画面用の辞書。画面に必要な項目だけを、JSONから抽出する"""
    sit, me, dec = rec["situation"], rec["self"], rec["decision"]

    hand = list(me["hand_with_trigger_tile"])
    if sit["trigger"] is None:                                 # 鳴いた直後: ツモ牌なし
        trigger, trigger_tile = None, None
    else:                                                      # きっかけの牌を手牌から分けて、末尾に「自摸」「上家打」などで表示
        trigger_tile = sit["trigger_tile"]
        trigger = "自摸" if sit["trigger"] == "draw" else f'{sit["trigger_actor"]}打'
        hand.pop(len(hand) - 1 - hand[::-1].index(trigger_tile))

    player_choice = parse_choice(dec["player_choice"], "decision.player_choice")
    ai_choice = parse_choice(dec["ai_choice"], "decision.ai_choice")
    loss = dec["loss"]

    return {
        "turn": sit["turn"],
        "wall_remaining": None,                                # JSONにはあるが、画面では従来どおり表示しない
        "trigger": trigger,
        "trigger_label": f"{trigger} " if trigger else "",
        "trigger_tile": trigger_tile,
        "hand": hand,
        "melds": [meld_view(m) for m in reversed(me.get("melds", []))],      # 新しく鳴いた副露を左に（元のレポートと同じ並び）
        "rivers": rivers_view(rec),
        "doras": dora_view(rec["meta"]),
        "player_choice": player_choice,
        "ai_choice": ai_choice,
        "loss": loss,
        "is_match": is_same_action(player_choice, ai_choice),
        "is_warning": loss is not None and abs(loss) >= threshold,
        "worst_rank": worst_rank,                              # AIアドバイスを出すワースト順位（対象外は None）
        "commentary": rec.get("commentary"),
    }


def build_report(records):
    """画面(result_manyhands.html)に渡すJSON全体を作る"""
    kyokus = {}                                                # 局の表示名 → 局。挿入順＝出現順
    ranks = worst_ranks([rec["decision"]["loss"] for rec in records])
    for i, rec in enumerate(records):
        title = kyoku_title(rec["meta"])
        if title not in kyokus:
            kyokus[title] = {
                "anchor": kyoku_anchor(title, 100 + len(kyokus)),
                "name": title,
                "end_status": "",                              # 返り値にない（空なら非表示）
                "winds": wind_roles(rec),                      # 場風・自風・オタ風（局の最初の局面から）
                "doras": dora_view(rec["meta"]),               # ドラ表示牌とドラ（局の最初の局面から）
                "seats": [seat_view(rec["self"] if o == "self" else (rec.get("others") or {}).get(o), l)
                          for o, l in RIVER_OWNERS],           # 局の最初の局面の点数・風・親
                "entries": [],
            }
        entry = entry_view(rec, EV_WARNING_THRESHOLD, ranks.get(i))
        prev = kyokus[title]["entries"][-1]["doras"] if kyokus[title]["entries"] else kyokus[title]["doras"]
        entry["dora_changed"] = entry["doras"] != prev                  # カンでドラ表示牌が増えた最初の局面
        kyokus[title]["entries"].append(entry)

    entries = [e for k in kyokus.values() for e in k["entries"]]
    total = len(entries)
    matched = sum(e["is_match"] for e in entries)
    warned = sum(e["is_warning"] for e in entries)
    match_rate = f"{matched / total * 100:.3f}%" if total > 0 else "0.000%"

    return {
        "title": REPORT_TITLE,
        "engine": AI_LABEL,
        "warning_threshold": EV_WARNING_THRESHOLD,
        "meta_items": [
            ["局数", len(kyokus)],
            ["局面数", total],
            ["AI一致率", f"{matched}/{total} = {match_rate}"],
            ["注意局面", f"{warned}/{total}（期待値差 {EV_WARNING_THRESHOLD} 以上）"],
            ["AIアドバイス", f"期待値差の大きい順にワースト{len(ranks)}"],
        ],
        "marks": {"worst": MARK_WORST, "warning": MARK_WARNING, "worst_n": ADVICE_WORST_N},
        "has_rivers": any(e["rivers"] for e in entries),          # 河の見方の説明を出すか
        "kyokus": list(kyokus.values()),
    }
