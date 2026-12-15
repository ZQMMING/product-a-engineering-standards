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
  const ELEMENTS_ZH = { Wood: '木', Fire: '火', Earth: '土', Metal: '金', Water: '水' };
  const element = (name) => (isZh() ? ELEMENTS_ZH[name] || name : name);
  const TEN_GOD_EN = {
    '比肩': 'Peer', '劫财': 'Rob Wealth', '食神': 'Eating God', '伤官': 'Hurting Officer',
    '偏财': 'Indirect Wealth', '正财': 'Direct Wealth', '七杀': 'Seven Killings',
    '正官': 'Direct Officer', '偏印': 'Indirect Resource', '正印': 'Direct Resource',
    '日主': 'Day Master', DAY_MASTER: 'Day Master',
  };
  const tenGod = (value) => {
    if (!value) return '';
    if (isZh()) return value === 'DAY_MASTER' ? '日主' : value;
    return TEN_GOD_EN[value] || value.replace(/_/g, ' ');
  };
  const labels = () => isZh()
    ? {
      calculated: '引擎计算', unavailable: '暂不可用', loading: '计算中…', error: '计算失败', source: '计算来源',
      retry: '重试', gateway: '引擎网关暂不可用，请稍后重试。',
      failed: '本次计算没有完成，页面显示的仍是上一次的结果。',
      failedFresh: '本次计算没有完成，下方仍是示例占位数据，不是你的命盘。',
    }
    : {
      calculated: 'ENGINE CALCULATED', unavailable: 'UNAVAILABLE', loading: 'CALCULATING…', error: 'CALCULATION FAILED', source: 'Calculation source',
      retry: 'Retry', gateway: 'The engine gateway is unreachable. Please try again shortly.',
      failed: 'This calculation did not finish; the page still shows the previous result.',
      failedFresh: 'This calculation did not finish; everything below is still sample placeholder data, not your chart.',
    };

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
    if (!panel || !canonical) return;
    const cell = (name) => panel.querySelector(`[data-field="${name}"]`);
    const loc = canonical.location || {};
    const civilRaw = canonical.civil_time || `${canonical.effective_date || ''}T${canonical.effective_time || ''}`;
    const civil = civilRaw.replace('T', ' ').slice(0, 16);
    const solar = canonical.effective_time || (canonical.true_solar_time || '').slice(11, 16);
    if (cell('civil')) cell('civil').textContent = civil || '—';
    if (cell('solar')) cell('solar').textContent = solar || '—';
    if (cell('zone')) cell('zone').textContent = canonical.timezone || '—';
    if (cell('place')) cell('place').textContent = loc.label || loc.id || '—';
    if (cell('resolver')) cell('resolver').textContent = `${canonical.resolver_version || '—'} / ${canonical.policy_version || '—'}`;
    const warn = document.querySelector('#sourceWarning');
    if (warn) {
      warn.textContent = (warnings || []).join(' · ');
      warn.hidden = !(warnings && warnings.length);
    }
    panel.hidden = false;
    const toggle = document.querySelector('#sourceToggle');
    if (toggle) toggle.setAttribute('aria-expanded', 'true');
    const glanceSolar = document.querySelector('#glanceTrueSolar');
    if (glanceSolar) glanceSolar.textContent = solar || '—';
    if (canonical.civil_time) {
      const lang = document.documentElement.lang || 'en';
      const dateText = new Intl.DateTimeFormat(lang, { day: 'numeric', month: 'long', year: 'numeric' }).format(new Date(canonical.civil_time));
      const birth = document.querySelector('#workspaceBirth');
      const place = document.querySelector('#workspacePlace');
      if (birth) birth.textContent = `${dateText} · ${canonical.civil_time.slice(11, 16)}`;
      if (place && loc.label) place.textContent = loc.label;
    }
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
      if (el) el.textContent = `${element(p.stem.element)} / ${element(p.branch.element)}`;
      card.dataset.tenGod = tenGod(p.ten_god);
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

    const glanceBirth = document.querySelector('#glanceBirthYear');
    const glanceMaster = document.querySelector('#glanceDayMaster');
    const glanceYearEl = document.querySelector('#glanceYearElement');
    if (glanceBirth) glanceBirth.textContent = byKey.year ? byKey.year.combined : glanceBirth.textContent;
    if (glanceMaster) glanceMaster.textContent = `${bazi.day_master.zh} · ${element(bazi.day_master.element)}`;
    if (glanceYearEl) glanceYearEl.textContent = byKey.year ? element(byKey.year.stem.element) : glanceYearEl.textContent;
    window.__liveCharts = Object.assign(window.__liveCharts || {}, { bazi });
    renderPillarDetail(byKey[typeof activePillar === 'string' ? activePillar : 'year'] || byKey.year);
    document.querySelectorAll('.mini-heading span').forEach((el) => {
      el.textContent = isZh() ? '引擎 · 基础校验' : 'ENGINE · BASIC VALIDATED';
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
        tenGod(pillar.ten_god) || '—',
        hidden,
        pillar.nayin ? (isZh() ? `纳音 ${pillar.nayin}` : `Na Yin ${pillar.nayin}`) : '',
      ].filter(Boolean);
      text.textContent = parts.join(' · ');
    }
    if (chips.length >= 3) {
      chips[0].textContent = `${isZh() ? '天干' : 'Stem'} · ${pillar.stem.zh}`;
      chips[1].textContent = `${isZh() ? '地支' : 'Branch'} · ${pillar.branch.zh}`;
      chips[2].textContent = `${isZh() ? '五行' : 'Element'} · ${element(pillar.stem.element)} / ${element(pillar.branch.element)}`;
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
      const majors = (p.stars || []).filter((s) => s.kind === 'major' && s.brightness);
      let em = cell.querySelector('em');
      if (!em) {
        em = document.createElement('em');
        cell.appendChild(em);
      }
      em.textContent = majors.map((s) => s.brightness).join(' · ');
      em.hidden = majors.length === 0;
    });
    window.__liveCharts = Object.assign(window.__liveCharts || {}, { ziwei });
    const center = document.querySelector('.palace-center i');
    if (center) center.textContent = isZh() ? '引擎' : 'ENGINE';
    const centerLabel = document.querySelector('.palace-center small');
    if (centerLabel) centerLabel.textContent = isZh() ? '宫位' : 'PALACES';
    document.querySelectorAll('.palace-cell > span').forEach((el) => { el.hidden = isZh(); });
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
      const major = (p.stars || []).filter((s) => s.kind === 'major').map((s) => `${s.name}${s.brightness ? `（${s.brightness}）` : ''}`).join('、') || (isZh() ? '无主星' : 'none');
      const minor = p.minor_stars.length ? p.minor_stars.join('、') : '—';
      const range = p.decadal && p.decadal.range ? `${p.decadal.range[0]}–${p.decadal.range[1]}` : '—';
      const decade = p.decadal ? `${p.decadal.stem || ''}${p.decadal.branch || ''}${p.decadal.changsheng ? ` · ${p.decadal.changsheng}` : ''}` : '—';
      text.textContent = isZh()
        ? [`宫干 ${p.stem || '—'}${p.branch || ''}`, `主星 ${major}`, `辅星 ${minor}`, `大限 ${range} · ${decade}`].join('\n')
        : [`Palace stem ${p.stem || '—'}${p.branch || ''}`, `Major ${major}`, `Minor ${minor}`, `Decade ${range} · ${decade}`].join('\n');
    }
    if (chips.length >= 3) {
      chips[0].textContent = `${isZh() ? '主星' : 'Major'} · ${p.major_stars.join('·') || '—'}`;
      chips[1].textContent = `${isZh() ? '四化' : 'Four transforms'} · ${(p.stars || []).filter((s) => s.mutagen).map((s) => `${s.name}${s.mutagen}`).join('·') || '—'}`;
      chips[2].textContent = `${isZh() ? '大限' : 'Decade'} · ${p.decadal && p.decadal.range ? `${p.decadal.range.join('–')} · ${p.decadal.stem || ''}${p.decadal.branch || ''}` : '—'}`;
    }
  }

  function renderHeluo(heluo) {
    if (!heluo) return;
    window.__liveCharts = Object.assign(window.__liveCharts || {}, { heluo });
    const foot = document.querySelector('.hex-footnote');
    if (foot) foot.textContent = isZh() ? '爻位与卦名由河洛引擎返回，不构成吉凶判断。' : 'Line positions and hexagram names are returned by the Heluo engine; no good/bad verdict is implied.';
    const evidence = document.querySelector('.source-mini b');
    if (evidence) evidence.textContent = isZh() ? '引擎 · 基础校验' : 'ENGINE · BASIC VALIDATED';
    const seq = document.querySelector('#hexSequence');
    if (seq) {
      const items = [
        [isZh() ? '先天' : 'Pre-Heaven', heluo.prenatal],
        [isZh() ? (document.documentElement.lang === 'zh-Hant' ? '後天' : '后天') : 'Later-Heaven', heluo.postnatal],
        [heluo.year ? `${isZh() ? '流年' : 'Annual'} ${heluo.year}` : (isZh() ? '流年' : 'Annual'), heluo.annual],
      ];
      seq.innerHTML = items.filter(([, h]) => h).map(([label, h]) => `<div class="hex-seq-row"><span>${label}</span><b>${h.name}</b><em>${isZh() ? '上' : 'upper'} ${h.upper} · ${isZh() ? '下' : 'lower'} ${h.lower}</em></div>`).join('');
    }
    if (typeof renderHex === 'function') renderHex();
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
    window.__liveCanonical = session.canonical_input;
    window.__liveProvenance = session.provenance || {};
    window.__liveWarnings = session.warnings || [];
    renderBazi(bazi);
    renderZiwei(ziwei);
    renderHeluo(heluo);
    setNote(session.canonical_input, session.provenance || {}, session.warnings);
    return session;
  }

  let lastForm = null;

  function ensureErrorBar() {
    let bar = document.querySelector('#liveError');
    if (bar) return bar;
    const host = document.querySelector('#workspace .chart-main') || document.querySelector('.chart-main');
    if (!host) return null;
    bar = document.createElement('div');
    bar.id = 'liveError';
    bar.className = 'live-error';
    bar.setAttribute('role', 'alert');
    bar.hidden = true;
    bar.innerHTML = '<span class="live-error-text"></span><button type="button" class="live-error-retry"></button>';
    bar.querySelector('.live-error-retry').addEventListener('click', () => {
      if (lastForm) runCalculation(lastForm);
    });
    host.insertBefore(bar, host.firstChild);
    return bar;
  }

  function setBusy(busy) {
    if (!form) return;
    const submit = form.querySelector('button[type="submit"]');
    form.classList.toggle('is-busy', busy);
    form.setAttribute('aria-busy', busy ? 'true' : 'false');
    if (submit) {
      submit.disabled = busy;
      if (busy) submit.dataset.idleLabel = submit.dataset.idleLabel || submit.textContent;
      submit.textContent = busy ? labels().loading : (submit.dataset.idleLabel || submit.textContent);
    }
  }

  async function runCalculation(target) {
    if (!target) return null;
    lastForm = target;
    const bar = ensureErrorBar();
    if (bar) bar.hidden = true;
    setBusy(true);
    try {
      const session = await calculate(target);
      if (bar) bar.hidden = true;
      return session;
    } catch (error) {
      showFailure(error);
      return null;
    } finally {
      setBusy(false);
    }
  }

  function showFailure(error) {
    badge(labels().error, 'error');
    const detail = error && error.payload && error.payload.message ? error.payload.message : (error && error.message ? error.message : 'unknown');
    const offline = !(error && error.payload);
    const bar = ensureErrorBar();
    if (bar) {
      const context = window.__liveSessionId ? labels().failed : labels().failedFresh;
      bar.querySelector('.live-error-text').textContent = offline
        ? `${context} ${labels().gateway}`
        : `${context} ${detail}`;
      bar.querySelector('.live-error-retry').textContent = labels().retry;
      bar.hidden = false;
    }
    if (typeof showToast === 'function') showToast(offline ? labels().gateway : detail);
  }

  function loadSample() {
    if (!form) return;
    form.querySelector('#birthDate').value = '1988-06-15';
    form.querySelector('#birthTime').value = '08:30';
    form.querySelector('#birthPlace').value = 'London';
    form.querySelector('#birthTimezone').value = 'Europe/London';
    form.querySelector('#birthSex').value = 'female';
    form.querySelector('#timeAccuracy').value = 'exact';
    runCalculation(form);
  }

  function refreshLive() {
    badge(labels().calculated, 'live');
    const charts = window.__liveCharts || {};
    if (charts.bazi) renderBazi(charts.bazi);
    if (charts.ziwei) renderZiwei(charts.ziwei);
    if (charts.heluo) renderHeluo(charts.heluo);
    if (window.__liveCanonical) setNote(window.__liveCanonical, window.__liveProvenance || {}, window.__liveWarnings || []);
  }

  document.addEventListener('DOMContentLoaded', () => {
    wireDetails();
    document.querySelector('#sampleChart')?.addEventListener('click', () => setTimeout(loadSample, 0));
    document.querySelector('#languageSelect')?.addEventListener('change', () => setTimeout(refreshLive, 0));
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
      runCalculation(form).then((session) => {
        if (session && chart && typeof setChart === 'function') setChart(chart);
      });
    }
  });

  const form = document.querySelector('#birthForm');
  if (form) {
    form.addEventListener('submit', () => {
      // app.js validates synchronously and opens the workspace first.
      setTimeout(() => {
        runCalculation(form);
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
