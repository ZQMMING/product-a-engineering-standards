/* Live calculation layer for Product A.
 *
 * Sits after app.js.  It never computes or infers chart values: it posts the
 * birth form to the A backend, then renders only what the engine returned.
 * Every label, stem and line below comes from the API response.
 */
(function () {
  const api = {
    async createSession(body) {
      const resp = await fetch('/v1/chart-sessions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await resp.json().catch(() => ({ message: 'invalid response' }));
      if (!resp.ok) throw Object.assign(new Error(data.message || 'calculation failed'), { payload: data });
      return data;
    },
    async system(sessionId, name, year) {
      const qs = name === 'heluo' && year ? `?year=${year}` : '';
      const resp = await fetch(`/v1/chart-sessions/${sessionId}/${name}${qs}`);
      const data = await resp.json().catch(() => ({ message: 'invalid response' }));
      if (!resp.ok) throw Object.assign(new Error(data.message || 'calculation failed'), { payload: data });
      return data.engine_result && data.engine_result.result;
    },
  };

  const isZh = () => document.documentElement.lang.startsWith('zh');
  const labels = () => isZh()
    ? { calculated: '引擎计算', unavailable: '暂不可用', loading: '计算中…', error: '计算失败', source: '计算来源' }
    : { calculated: 'ENGINE CALCULATED', unavailable: 'UNAVAILABLE', loading: 'CALCULATING…', error: 'CALCULATION FAILED', source: 'Calculation source' };

  function badge(text, tone) {
    document.querySelectorAll('.sample-tag').forEach((el) => {
      el.textContent = text;
      el.dataset.tone = tone || 'live';
    });
    if (tone === 'live') {
      const banner = document.querySelector('[data-i18n="demoBanner"]');
      if (banner) banner.textContent = isZh() ? '交互原型 · 引擎实时数据' : 'INTERACTIVE PROTOTYPE · LIVE ENGINE DATA';
    }
  }

  function setNote(canonical, provenance, warnings) {
    const panel = document.querySelector('#sourceNote');
    if (!panel) return;
    const body = panel.querySelector('p');
    if (!body) return;
    const lines = [
      `${labels().source}: ${provenance.gateway_version || 'engine-gateway'} · resolver ${canonical.resolver_version || '—'} · policy ${canonical.policy_version || '—'}`,
      `True solar: ${canonical.true_solar_time} (${canonical.timezone}); location ${canonical.location && canonical.location.id}`,
    ];
    (warnings || []).forEach((w) => lines.push(`Warning: ${w}`));
    body.textContent = lines.join(' · ');
  }

  function renderBazi(bazi) {
    if (!bazi) return;
    const cards = [...document.querySelectorAll('.pillar-card')];
    const byKey = {};
    (bazi.pillars || []).forEach((p) => { byKey[p.key] = p; });
    cards.forEach((card) => {
      const p = byKey[card.dataset.pillar];
      if (!p) return;
      const strongs = card.querySelectorAll('strong');
      if (strongs[0]) strongs[0].textContent = p.stem.zh;
      if (strongs[1]) strongs[1].textContent = p.branch.zh;
      const roman = card.querySelector('span');
      if (roman) roman.textContent = p.romanized;
      const el = card.querySelector('i');
      if (el) el.textContent = `${p.stem.element} / ${p.branch.element}`;
      card.dataset.tenGod = p.ten_god || '';
    });

    // Five element shares come from the engine balance, not from the browser.
    const bars = [...document.querySelectorAll('.element-bars > div')];
    const order = ['Wood', 'Fire', 'Earth', 'Metal', 'Water'];
    bars.forEach((row, idx) => {
      const share = bazi.five_elements[order[idx]] ?? 0;
      const bar = row.querySelector('i > b');
      if (bar) bar.style.width = `${Math.round(share * 100)}%`;
      const small = row.querySelector('small');
      if (small) small.textContent = `${Math.round(share * 100)}%`;
    });

    const cycles = document.querySelector('.cycle-timeline');
    if (cycles && bazi.luck_pillars) {
      const span = isZh() ? '十年大运' : '10-year cycle';
      cycles.innerHTML = bazi.luck_pillars.slice(0, 8).map((c, i) => `
        <button class="cycle-item${i === 0 ? ' active' : ''}">
          <small>${String(c.index).padStart(2, '0')}</small>
          <b>${c.stem}${c.branch}</b>
          <span>${span} · ${c.start_age}–${c.end_age}</span>
        </button>`).join('');
    }

    const glance = document.querySelectorAll('.aside-card .glance-row b');
    if (glance.length >= 3) {
      glance[0].textContent = byKey.year ? byKey.year.combined : glance[0].textContent;
      glance[1].textContent = `${bazi.day_master.zh} · ${bazi.day_master.element}`;
      glance[2].textContent = byKey.year ? byKey.year.stem.element : glance[2].textContent;
    }
    window.__liveCharts = Object.assign(window.__liveCharts || {}, { bazi });
    renderPillarDetail(byKey[typeof activePillar === 'string' ? activePillar : 'year'] || byKey.year);
    document.querySelectorAll('.mini-heading span').forEach((el) => {
      el.textContent = isZh() ? '引擎计算 · BASIC_VALIDATED' : 'ENGINE CALCULATED · BASIC_VALIDATED';
    });
    const sideNote = document.querySelector('.workspace-side-note p');
    if (sideNote) {
      sideNote.textContent = isZh()
        ? '四柱、五行与大运均由共享引擎计算，浏览器不做推断。'
        : 'Pillars, elements and cycles are calculated by the shared engine. The browser makes no inference.';
    }
  }

  function renderPillarDetail(pillar) {
    if (!pillar) return;
    const title = document.querySelector('#pillarDetailTitle');
    const text = document.querySelector('#pillarDetailText');
    const chips = document.querySelectorAll('#pillarDetail .detail-chips span');
    if (title) title.textContent = `${pillar.label} pillar · ${pillar.combined}`;
    if (text) {
      const hidden = pillar.hidden_stems && pillar.hidden_stems.length
        ? (isZh() ? `藏干 ${pillar.hidden_stems.join('、')}` : `hidden stems ${pillar.hidden_stems.join(', ')}`)
        : '';
      const parts = [
        isZh() ? '天干十神' : 'Stem ten god',
        pillar.ten_god || '—',
        hidden,
        pillar.nayin ? (isZh() ? `纳音 ${pillar.nayin}` : `Na Yin ${pillar.nayin}`) : '',
      ].filter(Boolean);
      text.textContent = parts.join(' · ');
    }
    if (chips.length >= 3) {
      chips[0].textContent = `${isZh() ? '天干' : 'Stem'} · ${pillar.stem.zh}`;
      chips[1].textContent = `${isZh() ? '地支' : 'Branch'} · ${pillar.branch.zh}`;
      chips[2].textContent = `${isZh() ? '五行' : 'Element'} · ${pillar.stem.element} / ${pillar.branch.element}`;
    }
  }

  function renderZiwei(ziwei) {
    if (!ziwei) return;
    const norm = (name) => name.replace(/宫/g, '宮');
    const byName = {};
    (ziwei.palaces || []).forEach((p) => { byName[norm(p.name)] = p; });
    document.querySelectorAll('.palace-cell').forEach((cell) => {
      const p = byName[cell.dataset.palace];
      if (!p) return;
      cell.dataset.stars = (p.major_stars || []).join('·');
      const starEl = cell.querySelector('b');
      if (starEl) starEl.textContent = p.major_stars.length ? p.major_stars.join('·') : (isZh() ? '无主星' : 'No major');
      cell.dataset.decadal = p.decadal && p.decadal.range ? `${p.decadal.range[0]}–${p.decadal.range[1]}` : '';
    });
    window.__liveCharts = Object.assign(window.__liveCharts || {}, { ziwei });
    const center = document.querySelector('.palace-center i');
    if (center) center.textContent = 'ENGINE';
    const active = byName[typeof activePalace === 'string' ? activePalace : '命宮'];
    if (active) renderPalaceDetail(active);
  }

  function renderPalaceDetail(p) {
    if (!p) return;
    const title = document.querySelector('#palaceTitle');
    const text = document.querySelector('#palaceText');
    const chips = document.querySelectorAll('.palace-detail .detail-chips span');
    if (title) title.textContent = `${p.name} · ${p.branch || ''}`;
    if (text) {
      const major = p.major_stars.length ? p.major_stars.join('、') : (isZh() ? '无主星' : 'none');
      const minor = p.minor_stars.length ? p.minor_stars.join('、') : '—';
      const range = p.decadal && p.decadal.range ? `${p.decadal.range[0]}–${p.decadal.range[1]}` : '—';
      text.textContent = isZh()
        ? `宫干 ${p.stem || '—'} · 主星 ${major} · 辅星 ${minor} · 大限 ${range}`
        : `Palace stem ${p.stem || '—'} · major ${major} · minor ${minor} · decade ${range}`;
    }
    if (chips.length >= 3) {
      chips[0].textContent = `${isZh() ? '主星' : 'Major'} · ${p.major_stars.join('·') || '—'}`;
      chips[1].textContent = `${isZh() ? '四化' : 'Four transforms'} · ${(p.stars || []).filter((s) => s.mutagen).map((s) => `${s.name}${s.mutagen}`).join('·') || '—'}`;
      chips[2].textContent = `${isZh() ? '大限' : 'Decade'} · ${p.decadal && p.decadal.range ? p.decadal.range.join('–') : '—'}`;
    }
  }

  function renderHeluo(heluo) {
    if (!heluo) return;
    window.__liveCharts = Object.assign(window.__liveCharts || {}, { heluo });
    const foot = document.querySelector('.hex-footnote');
    if (foot) foot.textContent = isZh() ? '爻位与卦名由河洛引擎返回，不构成吉凶判断。' : 'Line positions and hexagram names are returned by the Heluo engine; no good/bad verdict is implied.';
    const evidence = document.querySelector('.source-mini b');
    if (evidence) evidence.textContent = 'ENGINE · BASIC_VALIDATED';
    if (typeof renderHex === 'function') renderHex();
  }

  function wireHexLines() {
    const lines = document.querySelector('#hexLines');
    if (!lines) return;
    lines.addEventListener('click', (event) => {
      const button = event.target.closest('.hex-line');
      if (!button || !window.__liveCharts || !window.__liveCharts.heluo) return;
      const chart = window.__liveCharts.heluo;
      const key = typeof activeHex === 'string' ? activeHex : 'pre';
      const hex = key === 'pre' ? chart.prenatal : key === 'post' ? chart.postnatal : chart.annual;
      if (!hex || !hex.lines) return;
      const n = Number(button.dataset.line);
      const value = hex.lines[n - 1];
      setTimeout(() => {
        const text = document.querySelector('#lineText');
        if (!text) return;
        const yuan = hex.yuantang_index === n ? (isZh() ? ' · 元堂（当前主爻）' : ' · yuan tang (active line)') : '';
        text.textContent = isZh()
          ? `${hex.name} 第 ${n} 爻 · ${value > 0 ? '阳爻' : '阴爻'}${yuan}`
          : `${hex.name} line ${n} · ${value > 0 ? 'yang' : 'yin'}${yuan}`;
      }, 0);
    }, true);
  }

  function wireDetails() {
    // app.js writes placeholder detail copy on click; overwrite after its handler.
    document.querySelector('.pillars-grid')?.addEventListener('click', (event) => {
      const card = event.target.closest('.pillar-card');
      if (!card || !window.__liveCharts || !window.__liveCharts.bazi) return;
      const p = window.__liveCharts.bazi.pillars.find((x) => x.key === card.dataset.pillar);
      setTimeout(() => renderPillarDetail(p), 0);
    }, true);
    document.querySelector('.palace-grid')?.addEventListener('click', (event) => {
      const cell = event.target.closest('.palace-cell');
      if (!cell || !window.__liveCharts || !window.__liveCharts.ziwei) return;
      const name = cell.dataset.palace;
      const p = window.__liveCharts.ziwei.palaces.find((x) => x.name.replace(/宫/g, '宮') === name);
      setTimeout(() => renderPalaceDetail(p), 0);
    }, true);
  }

  async function calculate(form) {
    const zoneValue = form.querySelector('#birthTimezone').value;
    const timezone = zoneValue === 'other' ? form.querySelector('#customTimezone').value.trim() : zoneValue;
    const accuracy = form.querySelector('#timeAccuracy').value;
    const body = {
      birth_details: {
        date: form.querySelector('#birthDate').value,
        time: accuracy === 'unknown' ? null : form.querySelector('#birthTime').value,
        time_accuracy: accuracy,
        location: form.querySelector('#birthPlace').value.trim(),
        timezone: timezone || null,
        calendar: 'solar',
      },
      gender: form.querySelector('#birthSex').value,
      year: typeof selectedYear === 'number' ? selectedYear : new Date().getFullYear(),
      locale: document.documentElement.lang || 'en',
      consent: false,
    };
    if (body.gender !== 'male' && body.gender !== 'female') {
      throw new Error(isZh() ? '传统排盘需要明确性别' : 'A chart requires a defined sex for traditional rules');
    }

    badge(labels().loading, 'loading');
    const session = await api.createSession(body);
    window.__liveSessionId = session.session_id;
    const [bazi, ziwei, heluo] = await Promise.all([
      api.system(session.session_id, 'bazi'),
      api.system(session.session_id, 'ziwei'),
      api.system(session.session_id, 'heluo', body.year),
    ]);
    badge(labels().calculated, 'live');
    renderBazi(bazi);
    renderZiwei(ziwei);
    renderHeluo(heluo);
    setNote(session.canonical_input, session.provenance || {}, session.warnings);
    return session;
  }

  function showFailure(error) {
    badge(labels().error, 'error');
    const message = error && error.payload && error.payload.message ? error.payload.message : (error.message || 'unknown');
    if (typeof showToast === 'function') showToast(message);
  }

  document.addEventListener('DOMContentLoaded', () => {
    wireDetails();
    wireHexLines();
    // QA entry: ?sample=1 opens the golden London chart through the real API.
    if (new URLSearchParams(location.search).get('sample') === '1' && form) {
      form.querySelector('#birthDate').value = '1988-06-15';
      form.querySelector('#birthTime').value = '08:30';
      form.querySelector('#birthPlace').value = 'London';
      form.querySelector('#birthTimezone').value = 'Europe/London';
      form.querySelector('#birthSex').value = 'female';
      form.querySelector('#timeAccuracy').value = 'exact';
      if (typeof showView === 'function') showView('workspace', false);
      const chart = new URLSearchParams(location.search).get('chart');
      calculate(form).then(() => {
        if (chart && typeof setChart === 'function') setChart(chart);
      }).catch(showFailure);
    }
  });

  const form = document.querySelector('#birthForm');
  if (form) {
    form.addEventListener('submit', () => {
      // app.js validates synchronously and opens the workspace first.
      setTimeout(() => {
        calculate(form).catch(showFailure);
      }, 0);
    });
  }

  // Year switch: refetch the annual hexagram for the new year.
  ['#yearPrev', '#yearNext', '#reportYearPrev', '#reportYearNext'].forEach((sel) => {
    document.querySelector(sel)?.addEventListener('click', () => {
      if (!window.__liveSessionId || !window.__liveCharts || !window.__liveCharts.heluo) return;
      const year = typeof selectedYear === 'number' ? selectedYear : new Date().getFullYear();
      api.system(window.__liveSessionId, 'heluo', year).then((heluo) => {
        if (heluo) renderHeluo(heluo);
      }).catch(() => {});
    });
  });
}());
