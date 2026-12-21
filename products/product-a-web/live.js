/* Live calculation layer for the report website (repo directory: product-a-web).
 *
 * Sits after app.js. It never computes or infers chart values: it posts the
 * birth form to the backend, then renders only what the engine returned.
 * Every label, stem, star and line below comes from the API response.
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
      return data;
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
  const PILLAR_LABEL = {
    year: { zh: '年柱', en: 'Year' }, month: { zh: '月柱', en: 'Month' },
    day: { zh: '日柱', en: 'Day' }, hour: { zh: '时柱', en: 'Hour' },
  };
  // Engine palace names (simplified) -> the traditional-name keys used by the HTML cells.
  const PALACE_KEY = {
    '命宫': '命宮', '命宮': '命宮', '兄弟': '兄弟', '夫妻': '夫妻', '子女': '子女', '父母': '父母',
    '财帛': '財帛', '財帛': '財帛', '疾厄': '疾厄', '迁移': '遷移', '遷移': '遷移',
    '仆役': '交友', '僕役': '交友', '奴仆': '交友', '交友': '交友',
    '官禄': '官祿', '官祿': '官祿', '田宅': '田宅', '福德': '福德',
  };
  // Fixed 4×4 Zi Wei grid: earthly-branch positions around the centre (no inference, layout only).
  const BRANCH_POS = {
    '巳': [1, 1], '午': [1, 2], '未': [1, 3], '申': [1, 4],
    '辰': [2, 1], '酉': [2, 4],
    '卯': [3, 1], '戌': [3, 4],
    '寅': [4, 1], '丑': [4, 2], '子': [4, 3], '亥': [4, 4],
  };

  const esc = (value) => String(value == null ? '' : value).replace(/[&<>"']/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  const fmtAge = (v) => (typeof v === 'number' && Number.isFinite(v) ? String(Math.round(v * 10) / 10) : '—');

  const labels = () => isZh()
    ? {
      calculated: '引擎计算', unavailable: '暂不可用', loading: '计算中…', error: '计算失败', source: '计算来源',
      retry: '重试', gateway: '引擎网关暂不可用，请稍后重试。',
      failed: '本次计算没有完成，页面显示的仍是上一次的结果。',
      failedFresh: '本次计算没有完成，下方仍是示例占位数据，不是你的命盘。',
      partial: '部分体系暂不可用', yearLoading: '正在更新流年卦…',
    }
    : {
      calculated: 'ENGINE CALCULATED', unavailable: 'UNAVAILABLE', loading: 'CALCULATING…', error: 'CALCULATION FAILED', source: 'Calculation source',
      retry: 'Retry', gateway: 'The engine gateway is unreachable. Please try again shortly.',
      failed: 'This calculation did not finish; the page still shows the previous result.',
      failedFresh: 'This calculation did not finish; everything below is still sample placeholder data, not your chart.',
      partial: 'SOME SYSTEMS UNAVAILABLE', yearLoading: 'Updating annual hexagram…',
    };

  function badge(text, tone) {
    document.querySelectorAll('.sample-tag').forEach((el) => {
      el.textContent = text;
      el.dataset.tone = tone || 'live';
    });
    if (tone === 'live') {
      const banner = document.querySelector('[data-i18n="demoBanner"]');
      if (banner) banner.textContent = isZh() ? '引擎实时计算 · 支付尚未接入' : 'LIVE ENGINE DATA · PAYMENT NOT CONNECTED';
    }
  }

  let statusTimer = null;
  function setStatus(text, tone) {
    const el = document.querySelector('#liveStatus');
    if (!el) return;
    clearTimeout(statusTimer);
    el.textContent = text || '';
    el.dataset.tone = tone || '';
    el.hidden = !text;
    if (text && tone === 'ok') statusTimer = setTimeout(() => { el.hidden = true; el.textContent = ''; }, 2600);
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
      const active = typeof window.__cycleIndex === 'number' && window.__cycleIndex < bazi.luck_pillars.length
        ? window.__cycleIndex
        : pickCycleForYear(bazi);
      cycles.innerHTML = bazi.luck_pillars.map((c, i) => `
        <button type="button" class="cycle-item${i === active ? ' active' : ''}" data-cycle="${i}" aria-pressed="${i === active}" title="${esc(tenGod(c.ten_god))}">
          <small>${String(c.index).padStart(2, '0')}</small>
          <b>${esc(c.stem)}${esc(c.branch)}</b>
          <span>${esc(c.start_year)}–${esc(c.end_year)}</span>
          <em>${isZh() ? `约 ${esc(fmtAge(c.start_age))} 岁起` : `from age ${esc(fmtAge(c.start_age))}`}</em>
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

  function pickCycleForYear(bazi) {
    const list = (bazi && bazi.luck_pillars) || [];
    const idx = list.findIndex((c) => typeof c.start_year === 'number' && typeof c.end_year === 'number' && selectedYear >= c.start_year && selectedYear <= c.end_year);
    return idx >= 0 ? idx : 0;
  }

  function syncCycleHighlight() {
    const bazi = window.__liveCharts && window.__liveCharts.bazi;
    if (!bazi) return;
    const active = pickCycleForYear(bazi);
    window.__cycleIndex = active;
    document.querySelectorAll('.cycle-timeline .cycle-item').forEach((b, i) => {
      const on = i === active;
      b.classList.toggle('active', on);
      b.setAttribute('aria-pressed', String(on));
    });
  }

  function renderPillarDetail(pillar) {
    if (!pillar) return;
    const title = document.querySelector('#pillarDetailTitle');
    const text = document.querySelector('#pillarDetailText');
    const chips = document.querySelectorAll('#pillarDetail .detail-chips span');
    const label = PILLAR_LABEL[pillar.key] ? (isZh() ? PILLAR_LABEL[pillar.key].zh : PILLAR_LABEL[pillar.key].en) : (pillar.label || '');
    if (title) title.textContent = isZh() ? `${label} · ${pillar.combined}` : `${label} pillar · ${pillar.combined}`;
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
    const byKey = {};
    (ziwei.palaces || []).forEach((p) => {
      const key = PALACE_KEY[p.name] || PALACE_KEY[String(p.name || '').replace(/宫/g, '宮')];
      if (key) byKey[key] = p;
    });
    const cells = [...document.querySelectorAll('.palace-cell')];
    cells.forEach((cell) => {
      const p = byKey[cell.dataset.palace];
      if (!p) { cell.hidden = true; return; }
      cell.hidden = false;
      if (p.branch && BRANCH_POS[p.branch]) {
        const [row, col] = BRANCH_POS[p.branch];
        cell.style.gridRow = String(row);
        cell.style.gridColumn = String(col);
      }
      const majorStars = p.major_stars || [];
      cell.dataset.stars = majorStars.join('·');
      const starEl = cell.querySelector('b');
      if (starEl) starEl.textContent = majorStars.length ? majorStars.join('·') : (isZh() ? '无主星' : 'No major');
      cell.dataset.decadal = p.decadal && p.decadal.range ? `${p.decadal.range[0]}–${p.decadal.range[1]}` : '';
      const majors = (p.stars || []).filter((s) => s.kind === 'major' && s.brightness);
      let em = cell.querySelector('em');
      if (!em) {
        em = document.createElement('em');
        cell.appendChild(em);
      }
      em.textContent = majors.map((s) => s.brightness).join(' · ');
      em.hidden = majors.length === 0;
      cell.setAttribute('aria-label', `${p.name} ${p.branch || ''}${majorStars.length ? ' · ' + majorStars.join('、') : ''}`);
    });
    window.__liveCharts = Object.assign(window.__liveCharts || {}, { ziwei });
    const center = document.querySelector('.palace-center i');
    if (center) center.textContent = isZh() ? '引擎' : 'ENGINE';
    const centerLabel = document.querySelector('.palace-center small');
    if (centerLabel) centerLabel.textContent = isZh() ? '宫位' : 'PALACES';
    document.querySelectorAll('.palace-cell > span').forEach((el) => { el.hidden = isZh(); });
    const active = byKey[typeof activePalace === 'string' ? activePalace : '命宮'] || byKey['命宮'] || Object.values(byKey)[0];
    if (active) renderPalaceDetail(active);
  }

  function renderPalaceDetail(p) {
    if (!p) return;
    const title = document.querySelector('#palaceTitle');
    const text = document.querySelector('#palaceText');
    const chips = document.querySelectorAll('.palace-detail .detail-chips span');
    const zh = isZh();
    if (title) title.textContent = `${p.name} · ${p.branch || ''}`;
    if (text) {
      const major = (p.stars || []).filter((s) => s.kind === 'major')
        .map((s) => `${s.name}${s.brightness ? (zh ? `（${s.brightness}）` : ` (${s.brightness})`) : ''}`).join('、') || (zh ? '无主星' : 'none');
      const minor = (p.minor_stars && p.minor_stars.length) ? p.minor_stars.join('、') : '—';
      const range = p.decadal && p.decadal.range ? `${p.decadal.range[0]}–${p.decadal.range[1]}` : '—';
      const decade = p.decadal ? `${p.decadal.stem || ''}${p.decadal.branch || ''}${p.decadal.changsheng ? ` · ${p.decadal.changsheng}` : ''}` : '—';
      text.textContent = zh
        ? [`宫干 ${p.stem || '—'}${p.branch || ''}`, `主星 ${major}`, `辅星 ${minor}`, `大限 ${range} · ${decade}`].join('\n')
        : [`Palace stem ${p.stem || '—'}${p.branch || ''}`, `Major ${major}`, `Minor ${minor}`, `Decade ${range} · ${decade}`].join('\n');
    }
    if (chips.length >= 3) {
      const mutagens = (p.stars || []).filter((s) => s.mutagen).map((s) => `${s.name}${s.mutagen}`).join('·') || '—';
      chips[0].textContent = `${zh ? '主星' : 'Major'} · ${(p.major_stars || []).join('·') || '—'}`;
      chips[1].textContent = `${zh ? '四化' : 'Four transforms'} · ${mutagens}`;
      chips[2].textContent = `${zh ? '大限' : 'Decade'} · ${p.decadal && p.decadal.range ? `${p.decadal.range.join('–')} · ${p.decadal.stem || ''}${p.decadal.branch || ''}` : '—'}`;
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
      const zh = document.documentElement.lang === 'zh-Hant' ? '後天' : '后天';
      const items = [
        [isZh() ? '先天' : 'Pre-Heaven', heluo.prenatal],
        [isZh() ? zh : 'Later-Heaven', heluo.postnatal],
        [heluo.year ? `${isZh() ? '流年' : 'Annual'} ${heluo.year}` : (isZh() ? '流年' : 'Annual'), heluo.annual],
      ];
      seq.innerHTML = items.filter(([, h]) => h).map(([label, h]) => `<div class="hex-seq-row"><span>${esc(label)}</span><b>${esc(h.name)}</b><em>${isZh() ? '上' : 'upper'} ${esc(h.upper)} · ${isZh() ? '下' : 'lower'} ${esc(h.lower)}</em></div>`).join('');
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
      const p = window.__liveCharts.ziwei.palaces.find((x) => (PALACE_KEY[x.name] || PALACE_KEY[String(x.name || '').replace(/宫/g, '宮')]) === name);
      setTimeout(() => renderPalaceDetail(p), 0);
    }, true);
    // Cycle chips are re-rendered after each live calculation, so delegate instead of binding once.
    document.querySelector('.cycle-timeline')?.addEventListener('click', (event) => {
      const btn = event.target.closest('.cycle-item');
      if (!btn) return;
      const idx = Number(btn.dataset.cycle);
      if (!Number.isFinite(idx)) return;
      window.__cycleIndex = idx;
      document.querySelectorAll('.cycle-timeline .cycle-item').forEach((b, i) => {
        const on = i === idx;
        b.classList.toggle('active', on);
        b.setAttribute('aria-pressed', String(on));
      });
    });
  }

  const unwrap = (payload) => {
    if (!payload) return { result: null, availability: 'UNAVAILABLE' };
    const availability = payload.availability || (payload.engine_result && payload.engine_result.availability) || 'UNAVAILABLE';
    const result = payload.engine_result && payload.engine_result.result;
    return { result: availability === 'AVAILABLE' ? result : null, availability };
  };

  let lastForm = null;
  let calcSeq = 0;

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
    const chartMain = document.querySelector('.chart-main');
    if (chartMain) chartMain.classList.toggle('is-calculating', busy);
    if (submit) {
      submit.disabled = busy;
      if (busy) submit.dataset.idleLabel = submit.dataset.idleLabel || submit.textContent;
      submit.textContent = busy ? labels().loading : (submit.dataset.idleLabel || submit.textContent);
    }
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
      throw Object.assign(new Error(isZh() ? '传统排盘规则需要明确性别' : 'A chart requires a defined sex for traditional rules'), { payload: null, local: true });
    }

    const seq = ++calcSeq;
    badge(labels().loading, 'loading');
    setStatus(labels().loading, 'loading');
    const session = await api.createSession(body);
    if (seq !== calcSeq) return null;
    window.__liveSessionId = session.session_id;
    const [rb, rz, rh] = await Promise.all([
      api.system(session.session_id, 'bazi'),
      api.system(session.session_id, 'ziwei'),
      api.system(session.session_id, 'heluo', body.year),
    ]);
    if (seq !== calcSeq) return null;
    const bazi = unwrap(rb).result;
    const ziwei = unwrap(rz).result;
    const heluo = unwrap(rh).result;
    window.__liveCanonical = session.canonical_input;
    window.__liveProvenance = session.provenance || {};
    window.__liveWarnings = session.warnings || [];
    if (bazi) renderBazi(bazi);
    if (ziwei) renderZiwei(ziwei);
    if (heluo) renderHeluo(heluo);
    if (session.canonical_input) setNote(session.canonical_input, session.provenance || {}, session.warnings);
    if (bazi && ziwei && heluo) {
      badge(labels().calculated, 'live');
    } else {
      badge(labels().partial, 'error');
    }
    return session;
  }

  async function runCalculation(target) {
    if (!target) return null;
    lastForm = target;
    const bar = ensureErrorBar();
    if (bar) bar.hidden = true;
    setBusy(true);
    try {
      const session = await calculate(target);
      if (bar && session) bar.hidden = true;
      setStatus('', '');
      return session;
    } catch (error) {
      showFailure(error);
      setStatus(labels().error, 'error');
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
    const error = document.querySelector('#birthError');
    if (error) error.hidden = true;
    runCalculation(form);
  }

  function refreshLive() {
    if (window.__liveSessionId) badge(labels().calculated, 'live');
    else badge(typeof t === 'function' ? t('sampleData') : 'ILLUSTRATIVE DATA', 'demo');
    const charts = window.__liveCharts || {};
    if (charts.bazi) renderBazi(charts.bazi);
    if (charts.ziwei) renderZiwei(charts.ziwei);
    if (charts.heluo) renderHeluo(charts.heluo);
    if (window.__liveCanonical) setNote(window.__liveCanonical, window.__liveProvenance || {}, window.__liveWarnings || []);
  }

  document.addEventListener('DOMContentLoaded', () => {
    wireDetails();
    document.querySelector('#sampleChart')?.addEventListener('click', () => setTimeout(loadSample, 0));
    // QA entry: ?sample=1 opens the golden London chart through the real API.
    if (new URLSearchParams(location.search).get('sample') === '1' && form) {
      form.querySelector('#birthDate').value = '1988-06-15';
      form.querySelector('#birthTime').value = '08:30';
      form.querySelector('#birthPlace').value = 'London';
      form.querySelector('#birthTimezone').value = 'Europe/London';
      form.querySelector('#birthSex').value = 'female';
      form.querySelector('#timeAccuracy').value = 'exact';
      const requestedView = (location.hash || '').slice(1);
      if (typeof showView === 'function' && (!requestedView || requestedView === 'workspace')) showView('workspace', false);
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
        const error = document.querySelector('#birthError');
        if (form.checkValidity() && (!error || error.hidden)) runCalculation(form);
      }, 0);
    });
  }

  // Year switch: refetch the annual hexagram for the new year (never infer it in the browser).
  ['#yearPrev', '#yearNext', '#reportYearPrev', '#reportYearNext'].forEach((sel) => {
    document.querySelector(sel)?.addEventListener('click', () => {
      if (!window.__liveSessionId || !window.__liveCharts || !window.__liveCharts.heluo) return;
      const year = typeof selectedYear === 'number' ? selectedYear : new Date().getFullYear();
      setStatus(labels().yearLoading, 'loading');
      api.system(window.__liveSessionId, 'heluo', year).then((payload) => {
        const { result, availability } = unwrap(payload);
        if (!result) throw Object.assign(new Error(labels().unavailable), { payload: { message: `${labels().unavailable} (${availability})` } });
        renderHeluo(result);
        setStatus('', '');
      }).catch((err) => {
        setStatus('');
        if (typeof showToast === 'function') showToast((err && err.message) || labels().gateway);
      });
      syncCycleHighlight();
    });
  });

  // Public bridge for app.js (language re-render, year-driven UI state).
  window.LiorinLive = {
    refresh: refreshLive,
    recalc: () => (lastForm ? runCalculation(lastForm) : null),
    syncCycleHighlight,
  };
}());