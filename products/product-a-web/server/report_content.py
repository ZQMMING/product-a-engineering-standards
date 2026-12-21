"""Compute the chart and assemble the report model (BASIC_VALIDATED facts only).

The report currently contains only validated calculation facts returned by the shared
engine gateway: birth-time basis, four pillars, five-element shares, luck cycles, the
twelve Zi Wei palaces, and the Heluo hexagrams.  No structural interpretation, yearly
judgement or cross-system synthesis is invented here — those chapters wait for the
PRODUCTION_ADMITTED rules (ADR-008).

English labels plus zh-Hans / zh-Hant headings are provided; engine terms are shown as
returned (Chinese) with simple glosses only where already used by the website UI.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime, timezone

SYSTEMS = ("bazi", "ziwei", "heluo")

TEN_GOD_EN = {
    "比肩": "Peer", "劫财": "Rob Wealth", "食神": "Eating God", "伤官": "Hurting Officer",
    "偏财": "Indirect Wealth", "正财": "Direct Wealth", "七杀": "Seven Killings",
    "正官": "Direct Officer", "偏印": "Indirect Resource", "正印": "Direct Resource",
    "日主": "Day Master", "DAY_MASTER": "Day Master",
}
ELEMENT_EN = {"Wood": "Wood", "Fire": "Fire", "Earth": "Earth", "Metal": "Metal", "Water": "Water"}

L = {
    "en": {
        "doc_title": "Annual Chart Reference",
        "doc_sub": "Validated calculation record",
        "prepared_for": "Prepared for",
        "report_year": "Report year",
        "order_ref": "Order reference",
        "generated": "Generated (UTC)",
        "s1": "1. Basis of calculation",
        "civil": "Local civil time", "solar": "True solar time", "zone": "Time zone",
        "place": "Resolved birthplace", "accuracy": "Time accuracy", "boundary": "Day boundary",
        "resolver": "Resolver / policy", "warnings": "Warnings",
        "s2": "2. BaZi — Four Pillars",
        "pillar": "Pillar", "stem_branch": "Stem · Branch", "ten_god": "Ten God",
        "hidden": "Hidden stems", "nayin": "Na Yin", "day_master": "Day Master",
        "five_elements": "Five-element shares", "luck": "Major cycles (Da Yun)",
        "cycle": "Cycle", "years": "Years", "age": "Start age",
        "s3": "3. Zi Wei Dou Shu — Twelve Palaces",
        "palace": "Palace", "branch": "Branch", "major": "Major stars", "minor": "Minor stars",
        "decade": "Decade", "growth": "Growth phase", "meta": "Chart metadata",
        "lunar": "Lunar date", "hour": "Birth hour", "zodiac": "Zodiac", "bureau": "Five-element class",
        "s4": "4. Heluo — Hexagram structures",
        "pre": "Pre-Heaven hexagram", "post": "Later-Heaven hexagram", "annual": "Annual hexagram",
        "upper": "Upper trigram", "lower": "Lower trigram", "lines": "Lines (1 bottom → 6 top)",
        "yuantang": "Yuan Tang", "numbers": "Heaven / Earth numbers", "ganzhi": "Year pillar",
        "s5": "5. Scope, capabilities and limits",
        "s6": "6. Provenance",
        "capability_note": "Every section in this report comes from engines currently released as BASIC_VALIDATED. "
                           "The following paid chapters are not yet admitted and are intentionally omitted: "
                           "structural interpretation (pattern, disease-and-remedy, rescue rules), yearly judgement "
                           "and timing calls, cross-system synthesis, life-domain readings, and any health, financial "
                           "or relationship advice.",
        "interpretation": "Interpretation status", "interpretation_status": "NOT_EVALUABLE — pending PRODUCTION_ADMITTED rules",
        "disclaimer": "This document is a record of deterministic calculations within a traditional Chinese cultural framework. "
                      "It is not a scientific prediction of future events and not a substitute for professional advice.",
        "engine_col": "Engine", "version_col": "Version", "release_col": "Release status",
        "page": "LIORIN · Annual Chart Reference", "confidential": "Confidential — prepared for the named recipient",
    },
    "zh-Hans": {
        "doc_title": "年度命盘参考报告",
        "doc_sub": "已校验计算记录",
        "prepared_for": "交付对象", "report_year": "报告年份", "order_ref": "订单编号", "generated": "生成时间（UTC）",
        "s1": "一、计算口径", "civil": "当地民用时间", "solar": "真太阳时", "zone": "时区", "place": "解析出生地",
        "accuracy": "时间准确度", "boundary": "日界", "resolver": "解析器 / 政策版本", "warnings": "提示",
        "s2": "二、子平八字 · 四柱", "pillar": "柱", "stem_branch": "干支", "ten_god": "天干十神",
        "hidden": "藏干", "nayin": "纳音", "day_master": "日主", "five_elements": "五行占比",
        "luck": "大运", "cycle": "步", "years": "年份", "age": "起运年龄",
        "s3": "三、紫微斗数 · 十二宫", "palace": "宫位", "branch": "地支", "major": "主星",
        "minor": "辅星", "decade": "大限", "growth": "长生", "meta": "命盘信息",
        "lunar": "农历", "hour": "出生时辰", "zodiac": "生肖", "bureau": "五行局",
        "s4": "四、河洛 · 卦象结构", "pre": "先天卦", "post": "后天卦", "annual": "流年卦",
        "upper": "上卦", "lower": "下卦", "lines": "爻位（初爻在下，上爻在上）",
        "yuantang": "元堂", "numbers": "天数 / 地数", "ganzhi": "流年干支",
        "s5": "五、范围、能力与边界", "s6": "六、版本与溯源",
        "capability_note": "本报告所有内容均来自当前以 BASIC_VALIDATED 发布的引擎。以下付费章节尚未准入，本版有意不包含："
                           "格局与病药救应等结构解读、流年吉凶与应期判断、跨体系综合、生活领域解读，以及任何健康、财务或关系建议。",
        "interpretation": "解读层状态", "interpretation_status": "NOT_EVALUABLE — 等待 PRODUCTION_ADMITTED 规则",
        "disclaimer": "本文件是传统中国文化框架内的确定性计算记录，不是对未来事件的科学预测，也不替代专业意见。",
        "engine_col": "引擎", "version_col": "版本", "release_col": "发布状态",
        "page": "LIORIN · 年度命盘参考报告", "confidential": "机密 — 仅供指定收件人",
    },
    "zh-Hant": {
        "doc_title": "年度命盤參考報告",
        "doc_sub": "已校驗計算記錄",
        "prepared_for": "交付對象", "report_year": "報告年份", "order_ref": "訂單編號", "generated": "生成時間（UTC）",
        "s1": "一、計算口徑", "civil": "當地民用時間", "solar": "真太陽時", "zone": "時區", "place": "解析出生地",
        "accuracy": "時間準確度", "boundary": "日界", "resolver": "解析器 / 政策版本", "warnings": "提示",
        "s2": "二、子平八字 · 四柱", "pillar": "柱", "stem_branch": "干支", "ten_god": "天干十神",
        "hidden": "藏干", "nayin": "納音", "day_master": "日主", "five_elements": "五行佔比",
        "luck": "大運", "cycle": "步", "years": "年份", "age": "起運年齡",
        "s3": "三、紫微斗數 · 十二宮", "palace": "宮位", "branch": "地支", "major": "主星",
        "minor": "輔星", "decade": "大限", "growth": "長生", "meta": "命盤資訊",
        "lunar": "農曆", "hour": "出生時辰", "zodiac": "生肖", "bureau": "五行局",
        "s4": "四、河洛 · 卦象結構", "pre": "先天卦", "post": "後天卦", "annual": "流年卦",
        "upper": "上卦", "lower": "下卦", "lines": "爻位（初爻在下，上爻在上）",
        "yuantang": "元堂", "numbers": "天數 / 地數", "ganzhi": "流年干支",
        "s5": "五、範圍、能力與邊界", "s6": "六、版本與溯源",
        "capability_note": "本報告所有內容均來自目前以 BASIC_VALIDATED 發佈的引擎。以下付費章節尚未准入，本版有意不包含："
                           "格局與病藥救應等結構解讀、流年吉凶與應期判斷、跨體系綜合、生活領域解讀，以及任何健康、財務或關係建議。",
        "interpretation": "解讀層狀態", "interpretation_status": "NOT_EVALUABLE — 等待 PRODUCTION_ADMITTED 規則",
        "disclaimer": "本文件是傳統中國文化框架內的確定性計算記錄，不是對未來事件的科學預測，也不替代專業意見。",
        "engine_col": "引擎", "version_col": "版本", "release_col": "發布狀態",
        "page": "LIORIN · 年度命盤參考報告", "confidential": "機密 — 僅供指定收件人",
    },
}


class ReportGatewayError(RuntimeError):
    pass


def compute_chart(*, gateway_url: str, birth_details: dict, gender: str, year: int) -> dict:
    """Call the shared gateway /v1/compute/chart. Raises ReportGatewayError on any failure."""
    birth = {
        "date": birth_details.get("date"),
        "time_accuracy": birth_details.get("time_accuracy", "exact"),
        "calendar": "solar",
        "timezone": birth_details.get("timezone"),
        "label": birth_details.get("location") or "Unknown",
    }
    if birth_details.get("time"):
        birth["time"] = birth_details["time"]
    payload = {"birth": birth, "gender": gender, "systems": list(SYSTEMS), "year": int(year)}
    req = urllib.request.Request(
        gateway_url.rstrip("/") + "/v1/compute/chart",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            body = json.loads(raw)
            msg = body.get("message") or body.get("code") or raw[:200]
        except Exception:
            msg = raw[:200]
        raise ReportGatewayError(f"engine gateway rejected report input: {msg}") from exc
    except urllib.error.URLError as exc:
        raise ReportGatewayError("engine gateway is unreachable") from exc
    except (TimeoutError, json.JSONDecodeError) as exc:
        raise ReportGatewayError(f"engine gateway error: {type(exc).__name__}") from exc


def build_model(*, chart: dict, order_id: str, report_year: int, locale: str, email_masked: str) -> dict:
    """Turn the gateway chart payload into a render-ready, facts-only report model."""
    if not isinstance(chart, dict) or "systems" not in chart:
        raise ValueError("gateway chart payload missing systems")
    systems = chart.get("systems") or {}
    canonical = chart.get("canonical_input") or {}
    locale = locale if locale in L else "en"
    labels = L[locale]

    bazi_sys = systems.get("bazi") or {}
    ziwei_sys = systems.get("ziwei") or {}
    heluo_sys = systems.get("heluo") or {}

    def avail(sys_obj: dict) -> bool:
        return (sys_obj.get("availability") == "AVAILABLE") and isinstance(sys_obj.get("result"), dict)

    bazi = bazi_sys.get("result") if avail(bazi_sys) else None
    ziwei = ziwei_sys.get("result") if avail(ziwei_sys) else None
    heluo = heluo_sys.get("result") if avail(heluo_sys) else None

    # Minimal structural checks so that a partial engine answer cannot be labelled READY by accident.
    if not bazi or not bazi.get("pillars") or not bazi.get("day_master"):
        raise ValueError("bazi result incomplete")
    if not ziwei or not ziwei.get("palaces"):
        raise ValueError("ziwei result incomplete")
    if not heluo or not heluo.get("prenatal") or not heluo.get("postnatal") or not heluo.get("annual"):
        raise ValueError("heluo result incomplete")
    if len(bazi.get("pillars") or []) != 4:
        raise ValueError("bazi result must contain four pillars")

    meta_systems = {}
    for name, obj in (("bazi", bazi_sys), ("ziwei", ziwei_sys), ("heluo", heluo_sys)):
        meta_systems[name] = {
            "engine": obj.get("engine"),
            "engine_version": obj.get("engine_version"),
            "calculation_version": obj.get("calculation_version"),
            "availability": obj.get("availability"),
            "release": "BASIC_VALIDATED",
        }

    warnings = list(canonical.get("warnings") or [])
    return {
        "locale": locale,
        "labels": labels,
        "order_id": order_id,
        "email_masked": email_masked,
        "report_year": int(report_year),
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "basis": {
            "civil_time": canonical.get("civil_time"),
            "effective_date": canonical.get("effective_date"),
            "effective_time": canonical.get("effective_time"),
            "true_solar_time": canonical.get("true_solar_time"),
            "timezone": canonical.get("timezone"),
            "traditional_hour": canonical.get("traditional_hour"),
            "day_boundary": canonical.get("day_boundary"),
            "solar_time_policy": canonical.get("solar_time_policy"),
            "time_accuracy": canonical.get("time_accuracy"),
            "location_label": (canonical.get("location") or {}).get("label") or canonical.get("location_id"),
            "resolver_version": canonical.get("resolver_version"),
            "policy_version": canonical.get("policy_version"),
            "warnings": warnings,
        },
        "systems": {
            "bazi": bazi,
            "ziwei": ziwei,
            "heluo": heluo,
        },
        "system_meta": meta_systems,
        "provenance": chart.get("provenance") or {},
        "capability": {"release": "BASIC_VALIDATED", "interpretation": "NOT_EVALUABLE"},
    }


def validate_model(model: dict) -> None:
    """Raise ValueError if the model is missing the facts the PDF promises to show."""
    problems = []
    if not model.get("order_id"):
        problems.append("order_id")
    if not model.get("basis", {}).get("civil_time"):
        problems.append("basis.civil_time")
    bazi = model.get("systems", {}).get("bazi") or {}
    if len(bazi.get("pillars") or []) != 4:
        problems.append("bazi.pillars")
    if not bazi.get("day_master") or not isinstance(bazi.get("five_elements"), dict):
        problems.append("bazi.day_master/five_elements")
    ziwei = model.get("systems", {}).get("ziwei") or {}
    if len(ziwei.get("palaces") or []) < 12:
        problems.append("ziwei.palaces")
    heluo = model.get("systems", {}).get("heluo") or {}
    for key in ("prenatal", "postnatal", "annual"):
        h = heluo.get(key)
        if not isinstance(h, dict) or len(h.get("lines") or []) != 6:
            problems.append(f"heluo.{key}")
    if problems:
        raise ValueError("report model validation failed: " + ", ".join(problems))