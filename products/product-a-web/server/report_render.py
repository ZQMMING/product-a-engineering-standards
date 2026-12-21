"""Render the facts-only annual report model into a print-ready HTML document (A4 PDF via Chrome)."""

from __future__ import annotations

from html import escape as e

from report_content import ELEMENT_EN, TEN_GOD_EN

PILLAR_ZH = {"year": "年柱", "month": "月柱", "day": "日柱", "hour": "时柱"}
PALACE_EN = {
    "命宫": "Life", "兄弟": "Siblings", "夫妻": "Spouse", "子女": "Children",
    "财帛": "Wealth", "疾厄": "Health", "迁移": "Travel", "交友": "Friends",
    "仆役": "Friends", "官禄": "Career", "田宅": "Property", "福德": "Wellbeing", "父母": "Parents",
}


def _fmt(v) -> str:
    if v is None or v == "":
        return "—"
    return e(str(v))


def _age(v) -> str:
    try:
        return str(round(float(v), 1))
    except (TypeError, ValueError):
        return "—"


def _ten_god(value: str, locale: str) -> str:
    if not value:
        return "—"
    if locale.startswith("zh"):
        return "日主" if value == "DAY_MASTER" else value
    return TEN_GOD_EN.get(value, value.replace("_", " "))


def _element(name: str, locale: str) -> str:
    if locale.startswith("zh"):
        return {"Wood": "木", "Fire": "火", "Earth": "土", "Metal": "金", "Water": "水"}.get(name, name)
    return ELEMENT_EN.get(name, name)


def _hexagram_lines(lines: list, title: str) -> str:
    """I Ching convention: line 1 at the bottom, line 6 at the top."""
    rows = []
    indexed = list(enumerate(lines, start=1))
    for num, val in reversed(indexed):
        is_yang = val is not None and val > 0
        bar = '<div class="yl yang"><i></i></div>' if is_yang else '<div class="yl yin"><i></i><i></i></div>'
        rows.append(f'<div class="hx-row"><span class="hx-num">{num}</span>{bar}</div>')
    return f'<div class="hex" aria-label="{e(title)}">' + "".join(rows) + "</div>"


def render_report_html(model: dict) -> str:
    lb = model["labels"]
    zh = model["locale"].startswith("zh")
    basis = model["basis"]
    bazi = model["systems"]["bazi"]
    ziwei = model["systems"]["ziwei"]
    heluo = model["systems"]["heluo"]
    meta = model.get("system_meta", {})
    prov = model.get("provenance", {})

    # ---- BaZi blocks ----
    pillar_rows = []
    for p in bazi.get("pillars", []):
        key = p.get("key", "")
        label = PILLAR_ZH.get(key, p.get("label") or key) if zh else (p.get("label") or key)
        stem = (p.get("stem") or {}).get("zh", "")
        branch = (p.get("branch") or {}).get("zh", "")
        elem = f"{_element((p.get('stem') or {}).get('element', ''), model['locale'])} / {_element((p.get('branch') or {}).get('element', ''), model['locale'])}"
        pillar_rows.append(
            "<tr>"
            f"<th>{_fmt(label)}</th><td class=\"gz\">{_fmt(stem)}{_fmt(branch)}<small>{_fmt(p.get('romanized'))}</small></td>"
            f"<td>{_fmt(_ten_god(p.get('ten_god', ''), model['locale']))}</td>"
            f"<td>{_fmt('、'.join(p.get('hidden_stems') or []))}</td>"
            f"<td>{_fmt(p.get('nayin'))}</td><td>{_fmt(elem)}</td>"
            "</tr>"
        )
    dm = bazi.get("day_master") or {}
    dm_text = f"{_fmt(dm.get('zh'))} · {_fmt(_element(dm.get('element', ''), model['locale']))}"

    fe = bazi.get("five_elements") or {}
    order = ["Wood", "Fire", "Earth", "Metal", "Water"]
    fe_rows = []
    for name in order:
        share = float(fe.get(name) or 0)
        pct = round(share * 100)
        fe_rows.append(
            f'<div class="fe-row"><span>{_element(name, model["locale"])}</span>'
            f'<div class="fe-track"><b style="width:{pct}%"></b></div><em>{pct}%</em></div>'
        )

    luck_rows = []
    for c in bazi.get("luck_pillars") or []:
        luck_rows.append(
            "<tr>"
            f"<td class=\"num\">{int(c.get('index', 0)):02d}</td>"
            f"<td class=\"gz\">{_fmt(c.get('stem'))}{_fmt(c.get('branch'))}<small>{_fmt(c.get('romanized'))}</small></td>"
            f"<td>{_fmt(c.get('start_year'))}–{_fmt(c.get('end_year'))}</td>"
            f"<td>{_fmt(_age(c.get('start_age')))}</td>"
            "</tr>"
        )

    # ---- Zi Wei block ----
    ziwei_rows = []
    for p in ziwei.get("palaces", []):
        stars = []
        for s in p.get("stars") or []:
            if s.get("kind") == "major":
                stars.append(f"{s.get('name')}{'（' + s['brightness'] + '）' if s.get('brightness') else ''}")
            elif s.get("kind") == "minor":
                stars.append(s.get("name"))
        major = "、".join(s.get("name", "") for s in (p.get("stars") or []) if s.get("kind") == "major") or "—"
        majors_b = "、".join(
            f"{s.get('name')}{'（' + s['brightness'] + '）' if s.get('brightness') else ''}"
            for s in (p.get("stars") or []) if s.get("kind") == "major"
        ) or "—"
        minor = "、".join(p.get("minor_stars") or []) or "—"
        dec = p.get("decadal") or {}
        rng = dec.get("range") or []
        dec_text = f"{rng[0]}–{rng[1]} · {dec.get('stem', '')}{dec.get('branch', '')}" if len(rng) == 2 else "—"
        pname = p.get("name") or ""
        if not zh and pname in PALACE_EN:
            pname = f"{pname} · {PALACE_EN[pname]}"
        ziwei_rows.append(
            "<tr>"
            f"<th>{_fmt(pname)}<small>{_fmt(p.get('stem'))}{_fmt(p.get('branch'))}</small></th>"
            f"<td>{_fmt(majors_b)}</td><td>{_fmt(minor)}</td>"
            f"<td>{_fmt(dec_text)}</td><td>{_fmt(dec.get('changsheng'))}</td>"
            "</tr>"
        )
    zmeta = ziwei.get("meta") or {}

    # ---- Heluo block ----
    def hex_card(title: str, h: dict, extra: str = "") -> str:
        return (
            '<div class="hex-card">'
            f'<p class="hex-k">{e(title)}</p>'
            f'<h4>{_fmt(h.get("name"))}</h4>'
            f'<p class="hex-sub">{_fmt(lb["upper"])} {_fmt(h.get("upper"))} · {_fmt(lb["lower"])} {_fmt(h.get("lower"))}</p>'
            f'{_hexagram_lines(h.get("lines") or [], str(h.get("name") or ""))}'
            f'{extra}</div>'
        )

    annual = heluo.get("annual") or {}
    annual_extra = ""
    if annual.get("ganzhi"):
        annual_extra = f'<p class="hex-foot">{_fmt(lb["ganzhi"])} {_fmt(annual.get("ganzhi"))}' + (f' · age {_fmt(annual.get("age"))}' if not zh else f' · {_fmt(annual.get("age"))} 岁') + "</p>"
    yt = (heluo.get("yuantang") or {}).get("name")
    nums = heluo.get("numbers") or {}
    numbers_text = f"{nums.get('tian', '—')} / {nums.get('di', '—')}" if nums else "—"
    heluo_facts = (
        '<div class="fact-row">'
        f'<div><span>{e(lb["yuantang"])}</span><b>{_fmt(yt)}</b></div>'
        f'<div><span>{e(lb["numbers"])}</span><b>{_fmt(numbers_text)}</b></div>'
        f'<div><span>ti / yong</span><b>{_fmt((heluo.get("ti_yong") or {}).get("ti"))} / {_fmt((heluo.get("ti_yong") or {}).get("yong"))}</b></div>'
        "</div>"
    )

    warnings = basis.get("warnings") or []
    warn_html = (
        '<p class="warn"><b>' + e(lb["warnings"]) + ":</b> " + _fmt(" · ".join(warnings)) + "</p>"
        if warnings else ""
    )

    civil = _fmt((basis.get("civil_time") or "").replace("T", " ")[:16])
    solar_date = _fmt(basis.get("effective_date"))
    solar_time = _fmt(basis.get("effective_time"))

    sys_rows = []
    for name in ("bazi", "ziwei", "heluo"):
        m = meta.get(name) or {}
        ver = " / ".join(str(x) for x in [m.get("engine_version"), m.get("calculation_version")] if x)
        sys_rows.append(
            f"<tr><th>{_fmt(name)}</th><td>{_fmt(m.get('engine'))}</td><td>{_fmt(ver or '—')}</td><td>BASIC_VALIDATED · {_fmt(m.get('availability'))}</td></tr>"
        )

    doc = f"""<!doctype html>
<html lang="{'zh-CN' if model['locale'] == 'zh-Hans' else 'zh-TW' if model['locale'] == 'zh-Hant' else 'en'}">
<head>
<meta charset="utf-8">
<title>{e(lb['doc_title'])} — {model['report_year']}</title>
<style>
  @page {{ size: A4; margin: 17mm 15mm 16mm; }}
  * {{ box-sizing: border-box; }}
  html, body {{ margin: 0; padding: 0; }}
  body {{ font-family: 'EB Garamond', 'Noto Serif CJK SC', 'Noto Serif CJK TC', 'DejaVu Serif', Georgia, serif;
         color: #1c1712; font-size: 10.5pt; line-height: 1.55; background: #fff; }}
  h1, h2, h3, h4 {{ font-weight: 500; margin: 0; }}
  small {{ display: block; font-size: 8pt; color: #8b7d68; letter-spacing: .02em; }}
  p {{ margin: 0 0 6pt; }}
  .latin {{ letter-spacing: .04em; }}
  /* Cover */
  .cover {{ height: 262mm; display: flex; flex-direction: column; justify-content: space-between;
            break-after: page; padding: 6mm 0 2mm; }}
  .cover-top {{ display: flex; justify-content: space-between; align-items: flex-start; }}
  .brand {{ font-size: 20pt; letter-spacing: .16em; font-weight: 500; }}
  .brand small {{ letter-spacing: .18em; font-size: 7.5pt; margin-top: 3pt; }}
  .cover-kicker {{ font-size: 8pt; letter-spacing: .18em; text-transform: uppercase; color: #8a775a; text-align: right; }}
  .cover-main {{ padding: 6mm 0 0; }}
  .cover-year {{ font-size: 92pt; line-height: .92; color: #b2925f; letter-spacing: -.02em; margin: 0 0 8mm; }}
  .cover h1 {{ font-size: 34pt; line-height: 1.08; letter-spacing: -.01em; max-width: 150mm; }}
  .cover-sub {{ font-size: 12pt; color: #6b6256; margin-top: 5mm; max-width: 130mm; }}
  .rule {{ height: 1px; background: #cfc3af; margin: 8mm 0; }}
  .cover-meta {{ display: grid; grid-template-columns: 1fr 1fr; gap: 3mm 10mm; font-size: 9.5pt; }}
  .cover-meta span {{ display: block; font-size: 7.5pt; letter-spacing: .12em; text-transform: uppercase; color: #9a8a72; margin-bottom: 1mm; }}
  .cover-foot {{ font-size: 7.5pt; color: #8e8272; letter-spacing: .04em; }}
  /* Sections */
  section {{ break-before: auto; margin-bottom: 7mm; }}
  section.newpage {{ break-before: page; }}
  h2.sec {{ font-size: 16pt; letter-spacing: -.005em; margin: 0 0 3mm; padding-bottom: 2mm; border-bottom: 1px solid #d3c8b6; }}
  h3.sub {{ font-size: 11pt; margin: 4mm 0 1.5mm; color: #3c3124; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 9.3pt; }}
  tr {{ break-inside: avoid; }}
  th, td {{ text-align: left; padding: 2.1mm 2mm; border-bottom: 1px solid #e4dbcd; vertical-align: top; }}
  thead th {{ font-size: 7.5pt; letter-spacing: .1em; text-transform: uppercase; color: #98866a; border-bottom: 1px solid #cbbda7; font-weight: 500; }}
  tbody th {{ font-weight: 500; }}
  td.gz, td .gz {{ font-size: 12pt; letter-spacing: .08em; white-space: nowrap; }}
  td.gz small {{ display: inline; margin-left: 2mm; font-size: 7.8pt; letter-spacing: .03em; }}
  td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .kv {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 1.6mm 9mm; font-size: 9.6pt; }}
  .kv div {{ display: flex; justify-content: space-between; gap: 5mm; border-bottom: 1px solid #ece4d7; padding: 1.4mm 0; }}
  .kv span {{ color: #7c705f; font-size: 8.6pt; }}
  .kv b {{ font-weight: 500; text-align: right; }}
  .warn {{ margin-top: 2mm; padding: 2mm 3mm; background: #f3ece0; border-left: 2px solid #b08e5c; font-size: 8.8pt; color: #6a4f31; }}
  .fe-row {{ display: grid; grid-template-columns: 22mm 1fr 12mm; gap: 3mm; align-items: center; font-size: 9.2pt; margin: 1.3mm 0; }}
  .fe-track {{ height: 4pt; background: #e6ddcf; }}
  .fe-track b {{ display: block; height: 100%; background: #a98a5b; }}
  .fe-row em {{ font-style: normal; text-align: right; font-variant-numeric: tabular-nums; color: #6f6455; }}
  .hex-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 5mm; }}
  .hex-card {{ border: 1px solid #d9cebb; padding: 4mm 4mm 3mm; background: #fbf8f2; }}
  .hex-k {{ font-size: 7.5pt; letter-spacing: .12em; text-transform: uppercase; color: #958467; margin-bottom: 1.2mm; }}
  .hex-card h4 {{ font-size: 15pt; margin-bottom: 1mm; }}
  .hex-sub {{ font-size: 8.3pt; color: #7c705f; margin-bottom: 3mm; }}
  .hex {{ margin: 2mm 0 1mm; }}
  .hx-row {{ display: flex; align-items: center; gap: 2mm; margin: 1.2mm 0; }}
  .hx-num {{ width: 4mm; font-size: 7.5pt; color: #9a8a72; text-align: right; }}
  .yl {{ display: flex; gap: 2.2mm; width: 100%; }}
  .yl i {{ display: block; height: 2.6mm; background: #5d4f3c; flex: 1; }}
  .yl.yin i {{ flex: 1; }}
  .hex-foot {{ font-size: 8.2pt; color: #7e725f; margin: 2mm 0 0; }}
  .fact-row {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 4mm; margin-top: 5mm; border-top: 1px solid #d9cebb; padding-top: 3mm; }}
  .fact-row span {{ display: block; font-size: 7.5pt; letter-spacing: .12em; text-transform: uppercase; color: #98866a; margin-bottom: 1mm; }}
  .fact-row b {{ font-weight: 500; font-size: 11pt; }}
  .note {{ font-size: 9.2pt; color: #5f5548; line-height: 1.6; }}
  .status {{ display: inline-block; padding: 2.2mm 3.4mm; background: #f1eadf; border-left: 2px solid #a98a5b; font-size: 9pt; margin: 2mm 0 3mm; }}
  .limit-list {{ margin: 2mm 0 3mm; padding-left: 5mm; font-size: 9.2pt; color: #5f5548; }}
  .limit-list li {{ margin-bottom: 1mm; }}
  .foot {{ margin-top: 6mm; padding-top: 2.4mm; border-top: 1px solid #d9cebb; font-size: 7.6pt; color: #93866f; display: flex; justify-content: space-between; gap: 6mm; }}
</style>
</head>
<body>

<div class="cover">
  <div class="cover-top">
    <div class="brand">LIORIN<small>{e(lb['doc_sub'])} · {model['report_year']}</small></div>
    <div class="cover-kicker">{e(lb['doc_sub'])}<br>BASIC_VALIDATED</div>
  </div>
  <div class="cover-main">
    <div class="cover-year">{model['report_year']}</div>
    <h1>{e(lb['doc_title'])}</h1>
    <p class="cover-sub">{e(lb['doc_sub'])} — BaZi · Zi Wei Dou Shu · Heluo</p>
    <div class="rule"></div>
    <div class="cover-meta">
      <div><span>{e(lb['prepared_for'])}</span>{_fmt(model.get('email_masked'))}</div>
      <div><span>{e(lb['report_year'])}</span>{model['report_year']}</div>
      <div><span>{e(lb['order_ref'])}</span>{_fmt(model.get('order_id'))}</div>
      <div><span>{e(lb['generated'])}</span>{_fmt(model.get('generated_at'))}</div>
    </div>
  </div>
  <div class="cover-foot">{e(lb['disclaimer'])}</div>
</div>

<section>
  <h2 class="sec">{e(lb['s1'])}</h2>
  <div class="kv">
    <div><span>{e(lb['civil'])}</span><b>{civil}</b></div>
    <div><span>{e(lb['solar'])}</span><b>{solar_date} {solar_time}</b></div>
    <div><span>{e(lb['zone'])}</span><b>{_fmt(basis.get('timezone'))}</b></div>
    <div><span>{e(lb['place'])}</span><b>{_fmt(basis.get('location_label'))}</b></div>
    <div><span>{e(lb['accuracy'])}</span><b>{_fmt(basis.get('time_accuracy'))}</b></div>
    <div><span>{e(lb['boundary'])}</span><b>{_fmt(basis.get('day_boundary'))}</b></div>
    <div><span>{e(lb['resolver'])}</span><b>{_fmt(basis.get('resolver_version'))} / {_fmt(basis.get('policy_version'))}</b></div>
    <div><span>{e(lb['hour'])}</span><b>{_fmt(basis.get('traditional_hour'))}</b></div>
  </div>
  {warn_html}
  <p class="note" style="margin-top:3mm">{e('True solar time and the day boundary follow the shared time engine (time_engine); no recalculation is done in the browser or in this report generator.') if not zh else '真太阳时与日界均由共享时间引擎（time_engine）计算；浏览器和报告生成器均不重新推算。'}</p>
</section>

<section class="newpage">
  <h2 class="sec">{e(lb['s2'])}</h2>
  <table>
    <thead><tr><th>{e(lb['pillar'])}</th><th>{e(lb['stem_branch'])}</th><th>{e(lb['ten_god'])}</th><th>{e(lb['hidden'])}</th><th>{e(lb['nayin'])}</th><th>{'Element' if not zh else '五行'}</th></tr></thead>
    <tbody>{''.join(pillar_rows)}</tbody>
  </table>
  <p style="margin-top:3mm"><b>{e(lb['ten_god'])} / {e(lb['day_master'])}:</b> {_fmt(dm_text)}</p>
  <h3 class="sub">{e(lb['five_elements'])}</h3>
  {''.join(fe_rows)}
  <h3 class="sub">{e(lb['luck'])}</h3>
  <table>
    <thead><tr><th>{e(lb['cycle'])}</th><th>{e(lb['stem_branch'])}</th><th>{e(lb['years'])}</th><th>{e(lb['age'])}</th></tr></thead>
    <tbody>{''.join(luck_rows)}</tbody>
  </table>
</section>

<section class="newpage">
  <h2 class="sec">{e(lb['s3'])}</h2>
  <div class="kv" style="grid-template-columns:repeat(4,1fr);margin-bottom:3mm">
    <div><span>{e(lb['lunar'])}</span><b>{_fmt(zmeta.get('lunar_date'))}</b></div>
    <div><span>{e(lb['hour'])}</span><b>{_fmt(zmeta.get('time_text'))}</b></div>
    <div><span>{e(lb['bureau'])}</span><b>{_fmt(zmeta.get('five_elements_class'))}</b></div>
    <div><span>{e(lb['zodiac'])}</span><b>{_fmt(zmeta.get('zodiac'))}</b></div>
  </div>
  <table>
    <thead><tr><th>{e(lb['palace'])}</th><th>{e(lb['major'])}</th><th>{e(lb['minor'])}</th><th>{e(lb['decade'])}</th><th>{e(lb['growth'])}</th></tr></thead>
    <tbody>{''.join(ziwei_rows)}</tbody>
  </table>
</section>

<section class="newpage">
  <h2 class="sec">{e(lb['s4'])}</h2>
  <div class="hex-grid">
    {hex_card(lb['pre'], heluo.get('prenatal') or {})}
    {hex_card(lb['post'], heluo.get('postnatal') or {})}
    {hex_card(lb['annual'], annual, annual_extra)}
  </div>
  {heluo_facts}
</section>

<section class="newpage">
  <h2 class="sec">{e(lb['s5'])}</h2>
  <p class="note">{e(lb['capability_note'])}</p>
  <div class="status"><b>{e(lb['interpretation'])}:</b> {e(lb['interpretation_status'])}</div>
  <p class="note">{e(lb['disclaimer'])}</p>
  <h3 class="sub">{e(lb['s6'])}</h3>
  <table>
    <thead><tr><th>{e(lb['engine_col'])}</th><th>engine</th><th>{e(lb['version_col'])}</th><th>{e(lb['release_col'])}</th></tr></thead>
    <tbody>{''.join(sys_rows)}</tbody>
  </table>
  <div class="kv" style="margin-top:3mm">
    <div><span>gateway_version</span><b>{_fmt(prov.get('gateway_version'))}</b></div>
    <div><span>generated_at</span><b>{_fmt(prov.get('generated_at'))}</b></div>
    <div><span>resolver_version</span><b>{_fmt(prov.get('resolver_version'))}</b></div>
    <div><span>policy_version</span><b>{_fmt(prov.get('policy_version'))}</b></div>
  </div>
  <div class="foot">
    <span>{e(lb['page'])} · {model['report_year']}</span>
    <span>{e(lb['confidential'])}</span>
  </div>
</section>

</body>
</html>"""
    return doc