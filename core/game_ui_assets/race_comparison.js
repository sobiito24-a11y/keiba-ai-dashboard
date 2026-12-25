/* Display-only table controls. Prediction records and saved archives are read-only. */
(() => {
  'use strict';

  const numericType = type => type === 'number' || type === 'rank';
  const missing = (value, type) => numericType(type)
    ? typeof value !== 'number' || !Number.isFinite(value)
    : type === 'boolean' ? typeof value !== 'boolean'
      : typeof value !== 'string' || !value.trim();
  const folded = value => String(value ?? '').normalize('NFKC').toLocaleLowerCase('ja');
  const collator = new Intl.Collator('ja', {numeric: true, sensitivity: 'base'});

  function compareValues(a, b, type, direction = 'asc') {
    const am = missing(a, type), bm = missing(b, type);
    // Unknown values always remain last, including descending order.
    if (am !== bm) return am ? 1 : -1;
    if (am) return 0;
    const order = numericType(type) || type === 'boolean'
      ? (a === b ? 0 : a < b ? -1 : 1) : collator.compare(a, b);
    return (direction === 'desc' ? -1 : 1) * order;
  }


  // Sort displayed tiers, not the model's unique per-horse ranking.
  // Within each tier the verified independent-AI rank is ascending.
  const tierOrder = grade => ({S: 0, A: 1, B: 2, C: 3, D: 4})[grade] ?? null;
  const validRank = rank => Number.isInteger(rank) && rank > 0 ? rank : null;
  function compareHorses(a, b, key, type = 'text', direction = 'asc') {
    const av = a.values || {}, bv = b.values || {};
    const no = horse => validRank(Number(horse.values?.no ?? horse.no));
    if (key === 'research_sabcd') {
      return compareValues(tierOrder(av.research_sabcd), tierOrder(bv.research_sabcd), 'number', direction)
        || compareValues(validRank(av.independent_ai_rank), validRank(bv.independent_ai_rank), 'rank', 'asc')
        || compareValues(no(a), no(b), 'number', 'asc');
    }
    if (key === 'running_late_count' || key === 'running_front_count') {
      const coverage = key === 'running_late_count' ? 'running_late_n' : 'running_front_n';
      return compareValues(av[key], bv[key], 'number', direction)
        || compareValues(av[coverage], bv[coverage], 'number', 'desc')
        || compareValues(no(a), no(b), 'number', 'asc');
    }
    return compareValues(av[key], bv[key], type, direction)
      || compareValues(no(a), no(b), 'number', 'asc');
  }

  function compareFourTrial(a, b, trials, direction = 'asc') {
    const av = trials[String(a.no)] || {}, bv = trials[String(b.no)] || {};
    return compareValues(tierOrder(av.grade), tierOrder(bv.grade), 'number', direction)
      || compareValues(av.score, bv.score, 'number', 'desc')
      || compareValues(Number(a.no), Number(b.no), 'number', 'asc');
  }

  function cleanFilter(raw, spec) {
    if (!raw || typeof raw !== 'object' || !spec) return null;
    const result = {presence: ['known', 'missing'].includes(raw.presence) ? raw.presence : 'all'};
    if (result.presence === 'missing') return {presence: 'missing'};
    if (numericType(spec.type)) {
      for (const field of ['min', 'max']) {
        if (raw[field] !== '' && raw[field] !== null && raw[field] !== undefined) {
          const number = Number(raw[field]);
          if (!Number.isFinite(number)) throw new RangeError('範囲には有効な数値を入力してください。');
          result[field] = number;
        }
      }
      if (result.min !== undefined && result.max !== undefined && result.min > result.max)
        throw new RangeError('下限は上限以下にしてください。');
    }
    if (spec.type === 'text' || spec.text_key) {
      if (typeof raw.text === 'string' && raw.text.trim()) result.text = raw.text.trim();
    }
    if (spec.type === 'grade' && (spec.options || ['A', 'B', 'C', 'D']).includes(raw.choice)) result.choice = raw.choice;
    if (spec.type === 'boolean' && ['selected', 'unselected'].includes(raw.choice)) result.choice = raw.choice;
    return Object.keys(result).length > 1 || result.presence !== 'all' ? result : null;
  }

  function matchesFilter(value, filter, spec, textValue) {
    if (!filter) return true;
    const absent = missing(value, spec.type);
    if (filter.presence === 'missing') return absent;
    if (filter.presence === 'known' && absent) return false;
    if (filter.min !== undefined && (absent || value < filter.min)) return false;
    if (filter.max !== undefined && (absent || value > filter.max)) return false;
    if (filter.choice !== undefined) {
      if (spec.type === 'boolean') {
        if (absent || value !== (filter.choice === 'selected')) return false;
      } else if (absent || value !== filter.choice) return false;
    }
    if (filter.text && !folded(spec.text_key ? textValue : value).includes(folded(filter.text))) return false;
    return true;
  }

  // Compute the sticky inset relative to the table scrollport, not the
  // iframe viewport. An off-screen table must not leave a floating header.
  function headerInset(tableTop, tableBottom, headerHeight, visibleTop) {
    if (![tableTop, tableBottom, headerHeight, visibleTop].every(Number.isFinite)
        || headerHeight <= 0 || tableBottom <= visibleTop) return 0;
    return Math.max(0, Math.min(visibleTop - tableTop, tableBottom - tableTop - headerHeight));
  }

  // Both views use the current race's horse number and the same selection set.
  const checkHorseNo = input => input.dataset.userCheck ?? input.dataset.matchupCheck ?? input.dataset.compactCheck;
  function syncUserChecks(inputs, selection) {
    for (const input of inputs) {
      const checked = selection.has(checkHorseNo(input));
      input.checked = checked;
      input.closest('tr')?.classList.toggle('user-selected', checked);
    }
  }
  function bindUserChecks(inputs, horses, selection, refresh) {
    for (const input of inputs) input.addEventListener('change', () => {
      const no = checkHorseNo(input);
      if (!horses.has(no)) return;
      if (input.checked) selection.add(no); else selection.delete(no);
      refresh();
    });
  }

  // The pure comparison/filter rules can also be checked without a browser.
  const sortRevision = '2026.12.16-number-sort-1';
  function initialLineupSort(saved, specs, layoutRevision) {
    const preserveSort = saved.layoutRevision === layoutRevision &&
      saved.sortRevision === sortRevision && specs.has(saved.sort);
    return {sortRevision, sort: preserveSort ? saved.sort : 'no',
      direction: preserveSort && saved.direction === 'desc' ? 'desc' : 'asc'};
  }

  if (typeof module !== 'undefined' && module.exports)
    module.exports = {compareValues, compareHorses, compareFourTrial, cleanFilter, matchesFilter, missing, headerInset, syncUserChecks, bindUserChecks, initialLineupSort};
  if (typeof document === 'undefined') return;
  const data = JSON.parse(document.getElementById('race-data').textContent);
  if (data.experience !== 'race-comparison' || !Array.isArray(data.columns)) return;

  if (window.keibaComparison && window.keibaComparison.dispose) window.keibaComparison.dispose();
  const byId = id => document.getElementById(id);
  const specs = new Map(data.columns.map(spec => [spec.key, spec]));
  const horses = new Map(data.horses.map(horse => [String(horse.no), horse]));
  const body = document.querySelector('.explorer-table tbody');
  const tableScroll = document.querySelector('.explorer-table-scroll');
  const stateKey = 'keiba-comparison-workspace:' + data.race_key;
  const manualKey = 'keiba-manual-comparison:' + data.race_key;
  const userChecks = document.querySelectorAll('[data-user-check], [data-matchup-check], [data-compact-check]');
  let saved = {};
  let disposed = false;
  try {
    const stored = JSON.parse(sessionStorage.getItem(stateKey) || '{}');
    if (stored && typeof stored === 'object' && !Array.isArray(stored)) saved = stored;
  } catch (error) { /* Storage may be unavailable inside a private browser frame. */ }
  let oldSelection = [];
  try { oldSelection = JSON.parse(sessionStorage.getItem(manualKey) || '[]'); } catch (error) {}
  const savedSelection = Array.isArray(saved.selection) ? saved.selection : oldSelection;
  const selection = new Set((Array.isArray(savedSelection) ? savedSelection : []).map(String).filter(no => horses.has(no)));
  const practice = data.practice;
  const lockedPractice = practice && practice.record;
  let practiceAxis = lockedPractice ? lockedPractice.axis : null;
  let practiceSubmitting = false;
  let practicePanel, practiceAxisInput, practiceConfirm, practiceSkip, practiceStatus;
  if (practice) {
    if (lockedPractice) {
      selection.clear();
      for (const no of lockedPractice.horses || []) if (horses.has(String(no))) selection.add(String(no));
    }
    practicePanel = document.createElement('div');
    practicePanel.className = 'lineup-toolbar';
    practicePanel.style.margin = '8px 0';
    practicePanel.innerHTML = '<strong>予想検証（最大5頭）</strong><label>◎ 軸馬 <select id="practice-axis"></select></label><button type="button" id="practice-confirm">予想確定（変更不可）</button><button type="button" id="practice-skip">見送り確定</button><span role="status" id="practice-status"></span>';
    byId('selection-count').closest('.lineup-toolbar').after(practicePanel);
    practiceAxisInput = byId('practice-axis');
    practiceConfirm = byId('practice-confirm');
    practiceSkip = byId('practice-skip');
    practiceStatus = byId('practice-status');
    practiceAxisInput.addEventListener('change', () => {practiceAxis = practiceAxisInput.value || null;});
    function submitPractice(skip) {
      if (lockedPractice || practiceSubmitting || (!skip && (selection.size < 1 || selection.size > 5)) || (skip && selection.size)) return;
      practiceSubmitting = true;
      refreshPractice();
      if (typeof window.keibaSubmitPractice !== 'function' || !window.keibaSubmitPractice({
        race_id: data.race_key, horses: skip ? [] : [...selection], axis: skip ? null : practiceAxis, skip
      })) {practiceSubmitting = false; refreshPractice();}
    }
    practiceConfirm.addEventListener('click', () => submitPractice(false));
    practiceSkip.addEventListener('click', () => submitPractice(true));
    for (const input of userChecks) input.addEventListener('change', event => {
      const no = checkHorseNo(input);
      if (lockedPractice || practiceSubmitting || (input.checked && !selection.has(no) && selection.size >= 5)) {
        event.stopImmediatePropagation();
        refresh();
      }
    }, true);
  }
  function refreshPractice() {
    if (!practice) return;
    const frozen = Boolean(lockedPractice || practiceSubmitting);
    if (!selection.has(practiceAxis)) practiceAxis = null;
    practiceAxisInput.replaceChildren(new Option('指定なし', ''));
    for (const no of [...selection].sort((a,b)=>Number(a)-Number(b))) practiceAxisInput.add(new Option(no+'番',no));
    practiceAxisInput.value = practiceAxis || '';
    practiceAxisInput.disabled = frozen;
    practiceConfirm.disabled = frozen || selection.size < 1 || selection.size > 5;
    practiceSkip.disabled = frozen || selection.size !== 0;
    byId('clear-user-selection').disabled = frozen;
    for (const input of userChecks) input.disabled = frozen || (selection.size >= 5 && !selection.has(checkHorseNo(input)));
    practiceStatus.textContent = lockedPractice ? (lockedPractice.skipped ? '見送り確定済み' : '確定済み・変更不可') : practiceSubmitting ? '確定を送信中' : selection.size+' / 5頭';
  }
  const layoutRevision = '2026.12.24-compact-ui-1';
  let pickupNos = new Set();
  let pickupOnly = false;
  const state = {
    layoutRevision,
    ...initialLineupSort(saved, specs, layoutRevision),
    view: saved.layoutRevision === layoutRevision && [...document.querySelectorAll('input[name="lineup-view"]')].some(input => input.value === saved.view) ? saved.view : 'compact-basic',
    selectedOnly: saved.layoutRevision === layoutRevision && saved.selectedOnly === true,
    filters: {},
    panels: saved.panels && typeof saved.panels === 'object' ? saved.panels : {},
    openHorse: horses.has(String(saved.openHorse)) ? String(saved.openHorse) : null,
    scrollLeft: saved.layoutRevision === layoutRevision && Number.isFinite(saved.scrollLeft) && saved.scrollLeft >= 0 ? saved.scrollLeft : 0,
    scrollTop: saved.layoutRevision === layoutRevision && Number.isFinite(saved.scrollTop) && saved.scrollTop >= 0 ? saved.scrollTop : 0,
  };
  if (saved.layoutRevision === layoutRevision && saved.filters && typeof saved.filters === 'object') {
    for (const [key, filter] of Object.entries(saved.filters)) {
      if (!specs.has(key)) continue;
      if (key === 'research_sabcd' && saved.layoutRevision !== layoutRevision) continue;
      try {
        const clean = cleanFilter(filter, specs.get(key));
        if (clean) state.filters[key] = clean;
      } catch (error) { /* Discard invalid stored UI conditions only. */ }
    }
  }

  // Streamlit resizes this iframe to its content. CSS sticky alone only
  // knows the inner table scrollport. Read same-origin host geometry when
  // available and adjust the original th elements (no duplicated header).
  let headerFrame = 0, hostWindow = null, hostFrame = null, headerObserver = null;
  const header = tableScroll.querySelector('thead');
  try {
    if (window.parent !== window && window.frameElement) {
      hostWindow = window.parent;
      hostFrame = window.frameElement;
      // Access can fail in cross-origin embeds: retain native sticky there.
      void hostWindow.document.documentElement;
    }
  } catch (_) { hostWindow = null; hostFrame = null; }
  function updateHeader() {
    headerFrame = 0;
    if (disposed || !tableScroll.isConnected || !header) return;
    // iOS Safari/WebKit may change visualViewport.offsetTop and scrollport
    // geometry during a horizontal swipe. Do not translate the table header
    // across the iframe on phones; let the inner scroll container own sticky.
    if (window.matchMedia('(max-width:700px)').matches) {
      tableScroll.style.setProperty('--lineup-header-top', '0px');
      const height = hostWindow ? hostWindow.innerHeight : 0;
      if (Number.isFinite(height) && height > 0) {
        tableScroll.style.setProperty('--lineup-viewport-max-height',
          Math.max(160, Math.floor(height * .86)) + 'px');
      } else {
        tableScroll.style.removeProperty('--lineup-viewport-max-height');
      }
      return;
    }
    let inset = 0;
    try {
      if (hostWindow && hostFrame && hostFrame.isConnected) {
        const frame = hostFrame.getBoundingClientRect();
        const box = tableScroll.getBoundingClientRect();
        const viewport = hostWindow.visualViewport;
        let top = viewport ? viewport.offsetTop : 0;
        const height = viewport ? viewport.height : hostWindow.innerHeight;
        // Intersect the frame's ancestor scrollports and the app top bar.
        for (let node = hostFrame.parentElement; node; node = node.parentElement) {
          const css = hostWindow.getComputedStyle(node);
          if (/(auto|scroll|hidden|clip)/.test(css.overflowY)) {
            const r = node.getBoundingClientRect();
            top = Math.max(top, r.top + node.clientTop);
          }
        }
        const appHeader = hostWindow.document.querySelector('[data-testid="stHeader"]');
        if (appHeader) {
          const r = appHeader.getBoundingClientRect();
          if (r.height > 0 && r.top <= top + 1 && r.bottom > top
              && r.bottom < height) top = r.bottom;
        }
        const available = height * .78;
        tableScroll.style.setProperty('--lineup-viewport-max-height',
          Math.max(160, Math.floor(available)) + 'px');
        // A max-height change may alter the table's bottom; measure again.
        const current = tableScroll.getBoundingClientRect();
        const origin = frame.top + hostFrame.clientTop;
        inset = headerInset(origin + current.top + tableScroll.clientTop,
          origin + current.bottom, header.getBoundingClientRect().height, top);
      }
    } catch (_) { inset = 0; }
    tableScroll.style.setProperty('--lineup-header-top', inset + 'px');
  }
  function scheduleHeader() {
    if (!disposed && !headerFrame) headerFrame = requestAnimationFrame(updateHeader);
  }
  function scheduleHostScroll() {
    // A phone's horizontal swipe must not cause any sticky geometry writes.
    if (!window.matchMedia('(max-width:700px)').matches) scheduleHeader();
  }
  function disposeHeader() {
    if (headerFrame) cancelAnimationFrame(headerFrame);
    headerFrame = 0;
    if (headerObserver) headerObserver.disconnect();
    window.removeEventListener('resize', scheduleHeader);
    if (hostWindow) {
      hostWindow.removeEventListener('scroll', scheduleHostScroll, true);
      hostWindow.removeEventListener('resize', scheduleHeader);
      if (hostWindow.visualViewport) {
        hostWindow.visualViewport.removeEventListener('scroll', scheduleHostScroll);
        hostWindow.visualViewport.removeEventListener('resize', scheduleHeader);
      }
    }
    window.removeEventListener('pagehide', disposeHeader);
  }
  window.addEventListener('resize', scheduleHeader, {passive: true});
  if (hostWindow) {
    hostWindow.addEventListener('scroll', scheduleHostScroll, {capture: true, passive: true});
    hostWindow.addEventListener('resize', scheduleHeader, {passive: true});
    if (hostWindow.visualViewport) {
      hostWindow.visualViewport.addEventListener('scroll', scheduleHostScroll, {passive: true});
      hostWindow.visualViewport.addEventListener('resize', scheduleHeader, {passive: true});
    }
  }
  if (typeof ResizeObserver !== 'undefined') {
    headerObserver = new ResizeObserver(scheduleHeader);
    headerObserver.observe(tableScroll);
    if (header) headerObserver.observe(header);
  }
  window.addEventListener('pagehide', disposeHeader);
  scheduleHeader();

  function resize() {
    const detail = body.querySelector('.lineup-detail td');
    if (detail && header) {
      detail.colSpan = Math.max(1, [...header.querySelectorAll('th[data-column]')]
        .filter(cell => getComputedStyle(cell).display !== 'none').length);
    }
    scheduleHeader();
    if (typeof window.keibaFrameResize === 'function') {window.keibaFrameResize();return;}
    parent.postMessage({isStreamlitMessage: true, type: 'streamlit:setFrameHeight',
      height: Math.ceil(document.documentElement.getBoundingClientRect().height)}, '*');
  }
  function persist() {
    try {
      sessionStorage.setItem(stateKey, JSON.stringify({...state, selection: [...selection]}));
      sessionStorage.setItem(manualKey, JSON.stringify([...selection]));
    } catch (error) { /* Keep all controls working when browser storage is unavailable. */ }
  }
  function fieldValue(horse, key) {
    return key === 'user' ? selection.has(String(horse.no)) : (horse.values || {})[key];
  }
  function passes(horse, key, filter) {
    const spec = specs.get(key);
    return matchesFilter(fieldValue(horse, key), filter, spec, (horse.values || {})[spec.text_key]);
  }
  function detailFor(no) {
    return [...body.querySelectorAll('[data-detail-horse]')].find(detail => detail.dataset.detailHorse === no);
  }
  function filterDescription(key, filter) {
    const parts = [];
    if (filter.presence === 'missing') parts.push('未取得のみ');
    else {
      if (filter.presence === 'known') parts.push('取得済み');
      if (filter.min !== undefined) parts.push(filter.min + '以上');
      if (filter.max !== undefined) parts.push(filter.max + '以下');
      if (filter.text) parts.push('「' + filter.text + '」を含む');
      if (filter.choice) parts.push(filter.choice === 'selected' ? 'チェック済み' : filter.choice === 'unselected' ? '未チェック' : filter.choice);
    }
    return specs.get(key).label + '：' + parts.join('・');
  }
  function renderChips() {
    const host = byId('active-column-filters');
    host.replaceChildren();
    for (const [key, filter] of Object.entries(state.filters)) {
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.removeFilter = key;
      button.textContent = filterDescription(key, filter) + ' ×';
      button.setAttribute('aria-label', filterDescription(key, filter) + 'の絞り込みを解除');
      host.appendChild(button);
    }
    const count = byId('filter-count');
    if (count) count.textContent = Object.keys(state.filters).length ? Object.keys(state.filters).length + '条件' : '条件なし';
  }
  function refresh() {
    const spec = specs.get(state.sort);
    const rows = [...body.querySelectorAll('tr[data-horse]')];
    rows.sort((a, b) => {
      const ah = horses.get(a.dataset.horse), bh = horses.get(b.dataset.horse);
      // All normal columns retain their previous behavior. Only research
      // SABCD gets the saved pure-ability rank as its secondary sort key.
      if (['research_sabcd','running_late_count','running_front_count'].includes(state.sort))
        return compareHorses(ah, bh, state.sort, spec.type, state.direction);
      return compareValues(fieldValue(ah, state.sort), fieldValue(bh, state.sort),
                           spec.type, state.direction)
        || compareValues(fieldValue(ah, 'no'), fieldValue(bh, 'no'), 'number', 'asc');
    });
    let visible = 0;
    for (const row of rows) {
      const no = row.dataset.horse, horse = horses.get(no), checked = selection.has(no);
      row.hidden = (state.selectedOnly && !checked) || (pickupOnly && !pickupNos.has(no))
        || Object.entries(state.filters).some(([key, filter]) => !passes(horse, key, filter));
      const detail = detailFor(no);
      body.appendChild(row);
      if (detail) { detail.hidden = row.hidden; body.appendChild(detail); }
      if (!row.hidden) visible++;
    }
    syncUserChecks(userChecks, selection);
    refreshPractice();
    byId('selection-count').textContent = '自分の✓ ' + selection.size + '頭 / 表示 ' + visible + '頭';
    byId('lineup-empty').hidden = visible > 0;
    byId('lineup-filter').value = pickupOnly ? 'pickup' : state.selectedOnly ? 'selected' : 'all';
    document.dispatchEvent(new CustomEvent('keiba-pickup-filter', {detail:pickupOnly}));
    const sortMenu = byId('lineup-sort');
    // Preserve a header-triggered (or previously saved) sort without
    // permanently adding its column to the compact menu.
    sortMenu.querySelectorAll('option[data-current-column-sort]').forEach(option => option.remove());
    if (![...sortMenu.options].some(option => option.value === state.sort)) {
      const option = document.createElement('option');
      option.value = state.sort;
      option.textContent = '列順：' + spec.label;
      option.dataset.currentColumnSort = 'true';
      option.hidden = true;
      sortMenu.appendChild(option);
    }
    const rankOption = sortMenu.querySelector('option[value="research_sabcd"]');
    if (rankOption) rankOption.textContent = 'SABCD順';
    const filterRank = byId('filter-column').querySelector('option[value="research_sabcd"]');
    if (filterRank) filterRank.textContent = 'SABCD';
    sortMenu.value = state.sort;
    byId('lineup-direction').value = state.direction;
    document.querySelectorAll('th[data-column]').forEach(header => {
      const key = header.dataset.column;
      header.setAttribute('aria-sort', key === state.sort ? state.direction === 'asc' ? 'ascending' : 'descending' : 'none');
      const sortButton = header.querySelector('[data-column-sort]');
      if (sortButton) {
        sortButton.dataset.direction = key === state.sort ? state.direction : '';
        let indicator = sortButton.querySelector('.column-sort-indicator');
        if (!indicator) {
          indicator = document.createElement('span');
          indicator.className = 'column-sort-indicator';
          indicator.setAttribute('aria-hidden', 'true');
          sortButton.appendChild(indicator);
        }
        indicator.textContent = key === state.sort ? state.direction === 'asc' ? ' ↑' : ' ↓' : '';
      }
      const filterButton = header.querySelector('[data-column-filter]');
      if (filterButton) filterButton.dataset.active = String(Boolean(state.filters[key]));
    });
    const compactActive = state.view.startsWith('compact-');
    const compactRoot = byId('compact-lineup');
    const workspace = byId('lineup-workspace');
    if (workspace) workspace.dataset.compactView = String(compactActive);
    if (compactRoot) {
      compactRoot.hidden = !compactActive || state.view === 'compact-matchup';
      for (const pane of compactRoot.querySelectorAll('[data-compact-pane]')) {
        pane.hidden = pane.dataset.compactPane !== state.view;
        const tbody = pane.querySelector('tbody');
        if (!tbody) continue;
        const byNo = new Map([...tbody.querySelectorAll('[data-compact-no]')].map(r=>[r.dataset.compactNo,r]));
        for (const row of rows) {
          const compactRow=byNo.get(row.dataset.horse);
          if (compactRow) {compactRow.hidden=row.hidden;tbody.appendChild(compactRow);}
        }
      }
    }
    const matchupPanel = byId("matchup-panel");
    if (matchupPanel) {
      matchupPanel.hidden = !['matchup','compact-matchup'].includes(state.view);
      const mb=matchupPanel.querySelector('.matchup-table tbody');
      if (mb) {
        const byNo=new Map([...mb.querySelectorAll('[data-matchup-horse]')].map(r=>[r.dataset.matchupHorse,r]));
        for (const row of rows) {
          const match=byNo.get(row.dataset.horse);
          if (match) {match.hidden=state.view==='compact-matchup'&&row.hidden;mb.appendChild(match);}
        }
        const table=mb.closest('table');
        if (table.classList.contains('matchup-compact-columns')) {
          // Keep the original race data intact; hide only columns with no
          // confirmed record among the currently displayed horses.
          const heads=[...table.querySelectorAll('th[data-matchup-race]')];
          const visibleRaces=new Set([...mb.querySelectorAll('tr:not([hidden]) td.matchup-result')].map(td=>td.dataset.matchupCol));
          const filtered=state.view==='compact-matchup';
          let count=0;
          for (const head of heads) {
            const id=head.dataset.matchupRace;
            const hide=filtered&&!visibleRaces.has(id);
            head.hidden=hide;
            for (const el of table.querySelectorAll('[data-matchup-col]')) {
              if(el.dataset.matchupCol===id)el.hidden=hide;
            }
            if(!hide)count++;
          }
          table.style.setProperty('--matchup-width',(Number(table.dataset.matchupBaseWidth)+count*Number(table.dataset.matchupRaceWidth))+'px');
          table.style.setProperty('--matchup-mobile-width',(Number(table.dataset.matchupMobileBase)+count*Number(table.dataset.matchupMobileRaceWidth))+'px');
          const empty=byId('matchup-no-visible-race');
          if(empty)empty.hidden=!filtered||count>0;
        }
      }
    }
    if (!compactActive && window.keibaCloseCompact) window.keibaCloseCompact(true);
    else if (compactActive && window.keibaRefreshCompact) window.keibaRefreshCompact();

    for (const button of document.querySelectorAll('[data-compact-sort]')) {
      const active=button.dataset.compactSort===state.sort;
      button.setAttribute('aria-pressed',active?'true':'false');
      const header=button.closest('th');
      // A combined probability column has two independently sortable buttons.
      // Do not let its inactive button overwrite the selected header state.
      if(header){
        const anyActive=[...header.querySelectorAll('[data-compact-sort]')].some(b=>b.dataset.compactSort===state.sort);
        header.setAttribute('aria-sort',anyActive?(state.direction==='asc'?'ascending':'descending'):'none');
      }
    }
    renderChips();
    persist();
    resize();
  }
  const defaultDirection = key => ['unified_ai_score', 'score', 'ability', 'distance', 'course', 'star', 'away', 'reference_score', 'average', 'maximum', 'evidence_ai_points', 'evidence_base_mix', 'evidence_late_count', 'unified_trial_points', 'independent_ai_points', 'jockey_place_rate', 'running_late_count', 'running_front_count', 'compact_win', 'compact_top3', 'compact_recent_star_max', 'compact_recent_all_max'].includes(key) ? 'desc' : 'asc';
  function sortBy(key, toggle = false) {
    if (!specs.has(key)) return;
    state.direction = toggle && state.sort === key ? state.direction === 'asc' ? 'desc' : 'asc' : defaultDirection(key);
    state.sort = key;
    refresh();
  }
  function renderEditor() {
    const spec = specs.get(byId('filter-column').value);
    if (!spec) return;
    const filter = state.filters[spec.key] || {};
    byId('filter-number-fields').hidden = !numericType(spec.type);
    byId('filter-text-fields').hidden = spec.type !== 'text' && !spec.text_key;
    byId('filter-choice-field').hidden = !['grade', 'boolean'].includes(spec.type);
    byId('filter-presence').value = filter.presence || 'all';
    byId('filter-min').value = filter.min ?? '';
    byId('filter-max').value = filter.max ?? '';
    byId('filter-text').value = filter.text || '';
    const choice = byId('filter-choice');
    choice.replaceChildren();
    const options = [['', '指定なし'], ...(spec.type === 'grade' ? (spec.options || ['A', 'B', 'C', 'D']).map(grade => [grade, grade])
      : [['selected', 'チェック済み'], ['unselected', '未チェック']])];
    for (const [value, label] of options) {
      const option = document.createElement('option'); option.value = value; option.textContent = label; choice.appendChild(option);
    }
    choice.value = filter.choice || '';
    if (byId('column-filter-error')) byId('column-filter-error').textContent = '';
  }
  for (const [id, key, initial] of [['lineup-grade-visible','gradeVisible',false],['lineup-independent-visible','independentVisible',false],['lineup-trial-visible','trialVisible',false]]) {
    const input = byId(id);
    if (!input) continue;
    state[key] = saved.layoutRevision === layoutRevision && typeof saved[key] === 'boolean' ? saved[key] : initial;
    input.checked = state[key];
    input.addEventListener('change', () => {state[key] = input.checked; persist(); resize();});
  }
  for (const input of document.querySelectorAll('input[name="lineup-view"]')) {
    input.checked = state.view === input.value;
    input.addEventListener('change', () => {
      if (!input.checked) return;
      state.view = input.value;
      tableScroll.scrollLeft = 0;
      state.scrollLeft = 0;
      refresh();
    });
  }
  const evaluationToggle = byId('lineup-evaluation-visible');
  if (evaluationToggle) {
    state.evaluationVisible = saved.layoutRevision === layoutRevision && saved.evaluationVisible === true;
    evaluationToggle.checked = state.evaluationVisible;
    evaluationToggle.addEventListener('change', () => {
      state.evaluationVisible = evaluationToggle.checked;
      persist();
      resize();
    });
  }
  byId('lineup-sort').addEventListener('change', event => sortBy(event.target.value));
  byId('lineup-direction').addEventListener('change', event => {state.direction = event.target.value === 'desc' ? 'desc' : 'asc'; refresh();});
  byId('lineup-filter').addEventListener('change', event => {state.selectedOnly = event.target.value === 'selected'; pickupOnly = event.target.value === 'pickup' && pickupNos.size > 0; refresh();});
  document.querySelectorAll('[data-column-sort]').forEach(button => button.addEventListener('click', () => sortBy(button.dataset.columnSort, true)));
  document.querySelectorAll('[data-compact-sort]').forEach(button => button.addEventListener('click', () => sortBy(button.dataset.compactSort, true)));
  document.querySelectorAll('[data-column-filter]').forEach(button => button.addEventListener('click', () => {
    byId('lineup-filters').open = true;
    byId('filter-column').value = button.dataset.columnFilter;
    renderEditor();
    byId('lineup-filters').scrollIntoView({block: 'nearest'});
  }));
  bindUserChecks(userChecks, horses, selection, refresh);
  byId('clear-user-selection').addEventListener('click', () => {if (lockedPractice || practiceSubmitting) return; selection.clear(); refresh();});
  byId('filter-column').addEventListener('change', renderEditor);
  byId('add-column-filter').addEventListener('click', () => {
    const key = byId('filter-column').value;
    try {
      const filter = cleanFilter({presence: byId('filter-presence').value, min: byId('filter-min').value,
        max: byId('filter-max').value, text: byId('filter-text').value, choice: byId('filter-choice').value}, specs.get(key));
      if (filter) state.filters[key] = filter; else delete state.filters[key];
      if (byId('column-filter-error')) byId('column-filter-error').textContent = '';
      refresh();
    } catch (error) {
      if (!(error instanceof RangeError)) throw error;
      if (byId('column-filter-error')) byId('column-filter-error').textContent = error.message;
    }
  });
  for (const id of ['filter-min', 'filter-max', 'filter-text'])
    byId(id).addEventListener('keydown', event => {if (event.key === 'Enter') {event.preventDefault(); byId('add-column-filter').click();}});
  byId('active-column-filters').addEventListener('click', event => {
    const button = event.target.closest('[data-remove-filter]');
    if (button) {delete state.filters[button.dataset.removeFilter]; refresh(); renderEditor();}
  });
  byId('clear-column-filters').addEventListener('click', () => {
    state.filters = {}; state.selectedOnly = false; pickupOnly = false; refresh(); renderEditor();
  });
  document.querySelectorAll('details[data-persist-panel]').forEach(panel => {
    if (typeof state.panels[panel.id] === 'boolean') panel.open = state.panels[panel.id];
    panel.addEventListener('toggle', () => {state.panels[panel.id] = panel.open; persist(); resize();});
  });
  const saveScroll = () => {state.scrollLeft = tableScroll.scrollLeft; state.scrollTop = tableScroll.scrollTop; persist();};
  tableScroll.addEventListener('scroll', saveScroll, {passive: true});
  window.addEventListener('pagehide', saveScroll);
  window.keibaComparison = {
    has: no => selection.has(String(no)),
    isCompact: () => state.view.startsWith('compact-'),
    visibleOrder: () => [...body.querySelectorAll('tr[data-horse]:not([hidden])')].map(row=>row.dataset.horse),
    getOpenHorse: () => state.openHorse,
    setOpenHorse: no => {state.openHorse = horses.has(String(no)) ? String(no) : null; persist();},
    prepareOpen: no => {
      const horse = horses.get(String(no));
      if (!horse) return;
      if (state.selectedOnly && !selection.has(String(no))) state.selectedOnly = false;
      if (pickupOnly && !pickupNos.has(String(no))) pickupOnly = false;
      for (const [key, filter] of Object.entries(state.filters))
        if (!passes(horse, key, filter)) delete state.filters[key];
      refresh();
    },
    pickupOnly: () => pickupOnly,
    setPickupNos: nos => {
      pickupNos = new Set(nos.map(String));
      const option = byId('lineup-filter').querySelector('[value="pickup"]');
      if (option) option.disabled = !pickupNos.size;
      if (!pickupNos.size && pickupOnly) {pickupOnly = false; refresh();}
    },
    setPickupOnly: enabled => {
      pickupOnly = Boolean(enabled && pickupNos.size);
      if (pickupOnly) state.selectedOnly = false;
      refresh();
    },
    refresh,
    dispose: () => {disposed = true; disposeHeader(); window.removeEventListener('pagehide', saveScroll);},
  };
  // Post-race table is intentionally independent of prediction-table sorting.
  // Sort existing DOM rows only: no scores, marks or .keiba data are mutated.
  const postraceOrder = document.getElementById('postrace-order');
  const postraceBody = document.querySelector('#postrace-review .postrace-review-scroll tbody');
  if (postraceOrder && postraceBody) {
    const postraceRows = Array.from(postraceBody.querySelectorAll('tr[data-review-no]'));
    const rankOf = row => {
      const raw = row.dataset.reviewRank;
      return raw && Number.isFinite(Number(raw)) && Number(raw) > 0
        ? Number(raw) : null;
    };
    const scoreOf = row => {
      const raw = row.dataset.reviewScore;
      return raw && Number.isFinite(Number(raw)) ? Number(raw) : null;
    };
    postraceOrder.addEventListener('change', () => {
      const ranked = postraceOrder.value === 'ability';
      const sorted = postraceRows.slice().sort((a, b) => {
        const byNumber = Number(a.dataset.reviewNo) - Number(b.dataset.reviewNo);
        if (!ranked) return byNumber;
        const ra = rankOf(a), rb = rankOf(b);
        if (ra !== null && rb !== null && ra !== rb) return ra - rb;
        if ((ra === null) !== (rb === null)) return ra === null ? 1 : -1;
        const sa = scoreOf(a), sb = scoreOf(b);
        if (sa !== null && sb !== null && sa !== sb) return sb - sa;
        if ((sa === null) !== (sb === null)) return sa === null ? 1 : -1;
        return byNumber;
      });
      const fragment = document.createDocumentFragment();
      sorted.forEach(row => fragment.appendChild(row));
      postraceBody.appendChild(fragment);
    });
  }
  renderEditor();
  refresh();
  // The existing shared-detail listener is installed by the following script.
  setTimeout(() => {
    if (disposed) return;
    if (state.openHorse) document.dispatchEvent(new CustomEvent('keiba:restore-detail', {detail: {no: state.openHorse}}));
    requestAnimationFrame(() => {
      tableScroll.scrollLeft = state.scrollLeft;
      tableScroll.scrollTop = state.scrollTop;
      resize();
    });
  }, 0);
})();

/* Class-margin controls: local display only; no prediction or selection changes. */
(() => {
  if (typeof document === 'undefined') return;
  const panel = document.getElementById('class-margin-panel');
  if (!panel) return;
  const cls = panel.querySelector('#class-margin-class');
  const limit = panel.querySelector('#class-margin-limit');
  const rows = Array.from(panel.querySelectorAll('[data-class-margin-row]'));
  const empty = panel.querySelector('#class-margin-empty');
  function refreshMargins() {
    let count = 0;
    for (const row of rows) {
      const group = row.dataset.class;
      row.hidden = cls.value !== 'all' && group !== cls.value;
      if (!row.hidden) count++;
      const value = row.querySelector('[data-class-margin-value]');
      const margin = row.dataset.margin === '' ? null : Number(row.dataset.margin);
      const known = margin !== null && Number.isFinite(margin);
      const emphasis = known && (
        ((group === '上位' || group === '同級') && margin <= Number(limit.value)) ||
        (group === '下位' && row.dataset.finish === '1' && margin <= -0.3)
      );
      value.style.color = emphasis ? '#16834c' : '';
      value.style.fontWeight = emphasis ? 'bold' : '';
    }
    empty.hidden = count !== 0;
  }
  cls.addEventListener('change', refreshMargins);
  limit.addEventListener('change', refreshMargins);
  refreshMargins();
})();

(() => {
  if (typeof document === 'undefined' || !document.querySelector) return;
  const panel = document.querySelector('.flow-panel');
  if (!panel) return;
  panel.addEventListener('click', event => {
    const button = event.target.closest('button[data-flow-no]');
    if (!button) return;
    const select = button.getAttribute('aria-pressed') !== 'true';
    panel.querySelectorAll('button[data-flow-no]').forEach(item => {
      item.setAttribute('aria-pressed', String(select && item.dataset.flowNo === button.dataset.flowNo));
    });
  });
})();
