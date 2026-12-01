"""Engine adapters: frozen engines -> product-facing JSON.

Adapters are deliberately thin.  They translate identifiers (enum codes to
Chinese glyphs, dataclasses to JSON) and never judge good/bad luck.  Any
interpretation stays in the report layer, gated by admitted rules.
"""

from __future__ import annotations

import dataclasses
from datetime import date, datetime
from typing import Any

from bazi_paipan import bazi_engine as be
from bazi_paipan.bazi_adapter import BaziAdapter
from heluo import HeluoCanonical
from time_engine import POLICY_VERSION, RESOLVER_VERSION, TimeResolver
from ziwei.engine import ZiweiEngine

STEM_PINYIN = {
    "甲": "Jia", "乙": "Yi", "丙": "Bing", "丁": "Ding", "戊": "Wu",
    "己": "Ji", "庚": "Geng", "辛": "Xin", "壬": "Ren", "癸": "Gui",
}
BRANCH_PINYIN = {
    "子": "Zi", "丑": "Chou", "寅": "Yin", "卯": "Mao", "辰": "Chen",
    "巳": "Si", "午": "Wu", "未": "Wei", "申": "Shen", "酉": "You",
    "戌": "Xu", "亥": "Hai",
}
ELEMENT_EN = {
    "WOOD": "Wood", "FIRE": "Fire", "EARTH": "Earth", "METAL": "Metal", "WATER": "Water",
}
ELEMENT_CN = {"WOOD": "木", "FIRE": "火", "EARTH": "土", "METAL": "金", "WATER": "水"}
PILLAR_ORDER = ("year", "month", "day", "hour")
PILLAR_LABEL_EN = {"year": "Year", "month": "Month", "day": "Day", "hour": "Hour"}
# Trigram lines, bottom -> top (yang 1 / yin -1), used only when the engine
# does not carry explicit lines (prenatal hexagram).
TRIGRAM_LINES = {
    "乾": [1, 1, 1], "兑": [1, 1, -1], "离": [1, -1, 1], "震": [1, -1, -1],
    "巽": [-1, 1, 1], "坎": [-1, 1, -1], "艮": [-1, -1, 1], "坤": [-1, -1, -1],
}


def _stem(code: str) -> tuple[str, str]:
    zh = be.STEM_CN.get(code, code)
    return zh, STEM_PINYIN.get(zh, zh)


def _branch(code: str) -> tuple[str, str]:
    zh = be.BRANCH_CN.get(code, code)
    return zh, BRANCH_PINYIN.get(zh, zh)


def _pillar(raw: dict, *, key: str, chart: dict, index: int) -> dict:
    stem_zh, stem_py = _stem(raw["heavenly_stem"])
    branch_zh, branch_py = _branch(raw["earthly_branch"])
    hidden = (chart.get("hidden_stems") or {}).get(key, {}).get("all", [])
    hidden_zh = [be.STEM_CN.get(code, code) for code in hidden]
    return {
        "key": key,
        "label": PILLAR_LABEL_EN[key],
        "index": index,
        "stem": {"zh": stem_zh, "pinyin": stem_py, "element": ELEMENT_EN.get(raw["stem_element"], raw["stem_element"])},
        "branch": {"zh": branch_zh, "pinyin": branch_py, "element": ELEMENT_EN.get(raw["branch_element"], raw["branch_element"])},
        "combined": f"{stem_zh}{branch_zh}",
        "romanized": f"{stem_py} {branch_py}",
        "ten_god": raw.get("stem_ten_god"),
        "hidden_stems": hidden_zh,
        "nayin": (chart.get("nayin") or {}).get(key),
    }


def resolve_context(birth, *, resolver: TimeResolver | None = None):
    resolver = resolver or TimeResolver()
    return resolver.resolve_context(
        birth_date=birth.birth_date,
        hour=birth.hour,
        minute=birth.minute,
        timezone=birth.timezone,
        location=birth.location,
        apparent_solar=True,
        timezone_source="location_derived" if birth.timezone is None else "explicit_override",
        gender=birth.gender,
        second=0,
    )


def canonical_from_ctx(ctx) -> dict:
    return {
        "effective_date": ctx.effective_date.isoformat(),
        "effective_time": f"{ctx.effective_hour:02d}:{ctx.effective_minute:02d}",
        "true_solar_time": ctx.true_solar_datetime.isoformat(),
        "civil_time": ctx.birth_civil_datetime.isoformat(),
        "timezone": ctx.timezone,
        "traditional_hour": ctx.traditional_hour,
        "day_boundary": ctx.day_boundary_policy,
        "solar_time_policy": ctx.solar_time_policy,
        "location_id": ctx.location_id,
        "corrections": ctx.corrections,
        "warnings": list(ctx.warnings),
        "resolver_version": RESOLVER_VERSION,
        "policy_version": POLICY_VERSION,
    }


def compute_bazi(ctx, birth) -> dict:
    chart = BaziAdapter().compute(ctx, gender=birth.gender)
    raw = chart.to_dict()

    pillars = [_pillar(raw[f"{key}_pillar"], key=key, chart=raw, index=i + 1) for i, key in enumerate(PILLAR_ORDER)]
    balance = {ELEMENT_EN[k]: float(v) for k, v in raw["five_element_balance"].items()}
    start_age = float(raw.get("start_age") or 0.0)
    birth_year = birth.birth_date.year
    luck = []
    for idx, item in enumerate(raw.get("luck_pillars", [])):
        stem_zh, stem_py = _stem(item["heavenly_stem"])
        branch_zh, branch_py = _branch(item["earthly_branch"])
        from_age = round(start_age + idx * 10, 2)
        luck.append({
            "index": idx + 1,
            "stem": stem_zh,
            "branch": branch_zh,
            "romanized": f"{stem_py} {branch_py}",
            "ten_god": item.get("stem_ten_god"),
            "start_age": from_age,
            "end_age": round(from_age + 10, 2),
            "start_year": birth_year + int(from_age),
            "end_year": birth_year + int(from_age) + 9,
        })

    result = {
        "pillars": pillars,
        "day_master": {
            "zh": be.STEM_CN.get(raw["day_master"], raw["day_master"]),
            "pinyin": STEM_PINYIN.get(be.STEM_CN.get(raw["day_master"], ""), raw["day_master"]),
            "element": ELEMENT_EN.get(raw.get("day_master_element"), raw.get("day_master_element")),
        },
        "five_elements": balance,
        "luck_pillars": luck,
        "start_age": start_age,
        "engine_version": raw.get("engine_version"),
        "calculation_version": raw.get("calculation_version"),
    }
    return result


def compute_ziwei(ctx, birth) -> dict:
    from lunar_python import Solar

    hour = ctx.effective_hour
    minute = ctx.effective_minute
    lunar = Solar.fromYmdHms(ctx.effective_date.year, ctx.effective_date.month, ctx.effective_date.day, hour, minute, 0).getLunar()
    chart = ZiweiEngine().full_chart(
        (lunar.getYear(), lunar.getMonth(), lunar.getDay()),
        hour,
        birth.gender,
    )
    raw = chart.to_dict()
    palaces = []
    for name, palace in (raw.get("palaces") or {}).items():
        stars = []
        for star in palace.get("starDetail") or []:
            stars.append({
                "name": star.get("name"),
                "kind": star.get("kind"),
                "brightness": star.get("brightness") or None,
                "mutagen": star.get("mutagen") or None,
            })
        decadal = palace.get("decadalRange") or [None, None]
        palaces.append({
            "name": name,
            "stem": palace.get("stem"),
            "branch": palace.get("branch"),
            "major_stars": palace.get("major") or [],
            "minor_stars": palace.get("minor") or [],
            "adjective_stars": palace.get("adjective") or [],
            "stars": stars,
            "decadal": {
                "range": decadal,
                "stem": palace.get("decadalStem"),
                "branch": palace.get("decadalBranch"),
                "changsheng": palace.get("changsheng12"),
            },
        })
    return {
        "palaces": palaces,
        "meta": {
            "five_elements_class": raw.get("fiveElementsClass"),
            "soul_palace_main_stars": raw.get("soul_palace_main_stars"),
            "soul_star": raw.get("soul_star"),
            "body_star": raw.get("body_star"),
            "lunar_date": raw.get("lunar_date_text"),
            "time_text": raw.get("time_text"),
            "zodiac": raw.get("zodiac"),
        },
        "engine_version": getattr(chart, "source", None) or "ziwei",
    }


def compute_heluo(bazi_result: dict, canonical: dict, birth, year: int) -> dict:
    pairs = []
    for pillar in bazi_result["pillars"]:
        pairs.append((pillar["stem"]["zh"], pillar["branch"]["zh"]))
    hour_zh = canonical["traditional_hour"].replace("时", "")
    res = HeluoCanonical().calculate(
        pairs,
        birth.gender,
        hour_zh,
        birth_year=birth.birth_date.year,
        birth_date=birth.birth_date.isoformat(),
        true_solar_datetime=canonical["true_solar_time"],
    )

    def gua(obj) -> dict:
        lines = list(getattr(obj, "lines", []) or [])
        upper = getattr(obj, "upper_gua", None)
        lower = getattr(obj, "lower_gua", None)
        if len(lines) != 6 and upper in TRIGRAM_LINES and lower in TRIGRAM_LINES:
            lines = TRIGRAM_LINES[lower] + TRIGRAM_LINES[upper]
        return {
            "name": getattr(obj, "hexagram_name", None),
            "upper": upper,
            "lower": lower,
            "lines": lines,
        }

    annual = None
    for entry in (getattr(res.timeline, "yearly_hexagrams", None) or []):
        if entry.get("year") == year:
            annual = {
                "name": entry.get("hexagram"),
                "upper": entry.get("upper"),
                "lower": entry.get("lower"),
                "lines": entry.get("lines"),
                "ganzhi": entry.get("ganzhi"),
                "age": entry.get("age"),
                "yuantang_index": entry.get("yuantang_index"),
            }
            break
    structure = res.structure
    return {
        "prenatal": gua(res.prenatal),
        "postnatal": gua(res.postnatal),
        "annual": annual,
        "year": year,
        "ti_yong": getattr(structure, "ti_yong", None),
        "sheng_ke": getattr(structure, "sheng_ke", None),
        "yuantang": {
            "name": getattr(res.yuantang, "yuantang", None),
            "index": getattr(res.yuantang, "yuantang_index", None),
        },
        "seasonal": getattr(res, "seasonal_hexagram", None),
        "numbers": {
            "tian": getattr(res.numbers, "tian_shu", None),
            "di": getattr(res.numbers, "di_shu", None),
        },
    }
