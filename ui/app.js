'use strict';

/* Memory Dial UI. No framework, no build step. The graph layout is a seeded
   force simulation, so the same store produces the same picture every time. */

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const SVG_NS = 'http://www.w3.org/2000/svg';

const els = {
  status: $('#status'),
  resetBtn: $('#resetBtn'),
  compareBtn: $('#compareBtn'),
  themeBtn: $('#themeBtn'),
  banner: $('#banner'),
  bannerText: $('#bannerText'),
  undoBtn: $('#undoBtn'),
  sessionList: $('#sessionList'),
  graph: $('#graph'),
  graphEmpty: $('#graphEmpty'),
  graphHint: $('#graphHint'),
  legend: $('#legend'),
  memoryList: $('#memoryList'),
  memoryCount: $('#memoryCount'),
  agentFilter: $('#agentFilter'),
  skillFilter: $('#skillFilter'),
  askForm: $('#askForm'),
  question: $('#question'),
  suggestions: $('#suggestions'),
  answer: $('#answer'),
  eventCount: $('#eventCount'),
  eventList: $('#eventList'),
  compareModal: $('#compareModal'),
  closeCompare: $('#closeCompare'),
  compareQuestion: $('#compareQuestion'),
  compareMemory: $('#compareMemory'),
  runCompare: $('#runCompare'),
  colFresh: $('#colFresh'),
  colOne: $('#colOne'),
  colFull: $('#colFull'),
};

const state = {
  status: null,
  graph: { nodes: [], edges: [] },
  memories: [],
  sessions: [],
  events: [],
  agents: [],
  suggestions: [],
  store: null,
  agent: 'main',
  skill: '',
  question: '',
  selectedMemory: null,
  selectedCheckpoint: null,
  selectedNode: null,
  layout: null,
  layoutKey: '',
  compare: null,
  resetPrevious: null,
  undoTimer: null,
  graphWidth: 0,
  graphHeight: 0,
};

const KIND_LABELS = {
  decision: 'Decisions',
  fact: 'Facts',
  error_note: 'Error notes',
};

const FOCUS_EDGE_TYPES = new Set([
  'HAS', 'FROM', 'SCOPED_TO', 'SUPERSEDES', 'IN', 'CHANGED', 'INFORMED',
  'USED_SKILL', 'RUN_BY',
]);

/* ---------- boot ---------- */

document.addEventListener('DOMContentLoaded', init);

function init() {
  applySavedTheme();
  bindEvents();
  observeGraphSize();
  loadBootstrap().catch((error) => {
    showFatal(error.message);
  });
}

function observeGraphSize() {
  if (!window.ResizeObserver) return;
  const observer = new ResizeObserver(() => {
    const width = Math.round(els.graph.clientWidth);
    const height = Math.round(els.graph.clientHeight);
    if (!width || !height) return;
    if (width === state.graphWidth && height === state.graphHeight) return;
    state.graphWidth = width;
    state.graphHeight = height;
    state.layoutKey = '';
    renderGraph();
  });
  observer.observe(els.graph);
}

function bindEvents() {
  els.askForm.addEventListener('submit', (event) => {
    event.preventDefault();
    state.question = els.question.value.trim();
    if (state.question) askQuestion();
  });

  els.agentFilter.addEventListener('change', () => {
    state.agent = els.agentFilter.value || 'main';
    state.selectedMemory = null;
    state.selectedCheckpoint = null;
    state.selectedNode = null;
    renderMemories();
    applyGraphSelection();
    if (!els.compareModal.hidden) populateCompareMemories();
    askQuestion();
  });

  els.skillFilter.addEventListener('change', () => {
    state.skill = els.skillFilter.value;
    renderMemories();
    applyGraphSelection();
  });

  els.resetBtn.addEventListener('click', resetAll);
  els.undoBtn.addEventListener('click', undoReset);
  els.compareBtn.addEventListener('click', openCompare);
  els.closeCompare.addEventListener('click', closeCompare);
  els.runCompare.addEventListener('click', runCompare);
  els.themeBtn.addEventListener('click', toggleTheme);

  els.compareModal.addEventListener('click', (event) => {
    if (event.target === els.compareModal) closeCompare();
  });

  els.compareQuestion.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      event.preventDefault();
      runCompare();
    }
  });

  els.compareMemory.addEventListener('change', runCompare);

  els.graph.addEventListener('click', (event) => {
    if (event.target === els.graph) {
      state.selectedMemory = null;
      state.selectedCheckpoint = null;
      state.selectedNode = null;
      renderSessions();
      renderMemories();
      applyGraphSelection();
    }
  });

  let resizeTimer = null;
  window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      state.layoutKey = '';
      renderGraph();
    }, 120);
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      if (!els.compareModal.hidden) closeCompare();
      else if (!els.banner.hidden) hideBanner();
    }
    if ((event.key === 'r' || event.key === 'R') && !isTyping(event.target)) {
      if (!els.compareModal.hidden) return;
      event.preventDefault();
      resetAll();
    }
  });
}

async function loadBootstrap() {
  const data = await api('/api/bootstrap');
  state.status = data.status;
  state.graph = data.graph;
  state.memories = data.memories;
  state.sessions = data.sessions;
  state.events = data.events;
  state.agents = data.agents || [];
  state.suggestions = data.suggestions || [];
  state.store = data.store;

  populateAgents();
  populateSkills();
  renderSuggestions();

  state.question = state.suggestions[0]?.question || 'How should the export endpoint paginate large results?';
  els.question.value = state.question;

  applySnapshot(data);
  els.graphEmpty.hidden = true;
  await askQuestion();
}

/* ---------- API ---------- */

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  const data = await response.json().catch(() => ({ error: response.statusText }));
  if (!response.ok) throw new Error(data.error || response.statusText);
  return data;
}

/* ---------- snapshot and render ---------- */

function applySnapshot(snapshot) {
  if (snapshot.status) state.status = snapshot.status;
  if (snapshot.graph) state.graph = snapshot.graph;
  if (snapshot.memories) state.memories = snapshot.memories;
  if (snapshot.sessions) state.sessions = snapshot.sessions;
  if (snapshot.events) state.events = snapshot.events;
  renderStatus();
  renderSessions();
  renderGraph();
  renderMemories();
  renderEvents();
}

function renderStatus() {
  if (!state.status) {
    els.status.textContent = 'Loading…';
    els.status.classList.remove('has-active');
    return;
  }
  const { active, inactive } = state.status;
  els.status.textContent = `${active} active · ${inactive} off`;
  els.status.classList.toggle('has-active', active > 0);
}

function renderSessions() {
  els.sessionList.replaceChildren();
  if (!state.sessions.length) {
    els.sessionList.append(el('p', 'answer-placeholder', 'No sessions in the store.'));
    return;
  }
  for (const session of state.sessions) {
    const card = el('div', 'session');
    const head = el('div', 'session-head');
    head.append(el('span', 'session-title', session.title || session.id));
    head.append(el('span', 'session-date', formatDay(session.started_at)));
    card.append(head);

    const ticks = el('div', 'ticks');
    for (const checkpoint of session.checkpoints || []) {
      const tick = document.createElement('button');
      tick.type = 'button';
      tick.className = 'tick';
      tick.dataset.checkpoint = checkpoint.id;
      tick.setAttribute('aria-pressed', String(state.selectedCheckpoint === checkpoint.id));
      tick.title = `${checkpoint.id} · ${checkpoint.summary}`;
      tick.textContent = checkpoint.summary;
      tick.addEventListener('click', () => selectCheckpoint(checkpoint.id));
      ticks.append(tick);
    }
    card.append(ticks);
    els.sessionList.append(card);
  }
}

function renderMemories() {
  els.memoryList.replaceChildren();
  const visible = visibleMemories();
  const active = visible.filter((memory) => memory.active).length;
  els.memoryCount.textContent = `${visible.length} shown · ${active} active`;

  if (!visible.length) {
    els.memoryList.append(
      el('p', 'answer-placeholder', 'No memories match these filters. The active set is unchanged.')
    );
    return;
  }

  for (const kind of ['decision', 'fact', 'error_note']) {
    const group = visible.filter((memory) => memory.kind === kind);
    if (!group.length) continue;

    const section = el('div', 'memory-group');
    const head = el('div', 'group-head');
    head.append(el('span', null, KIND_LABELS[kind] || kind));
    head.append(el('span', null, String(group.length)));
    section.append(head);

    for (const memory of group) {
      section.append(memoryRow(memory));
    }
    els.memoryList.append(section);
  }
}

function memoryRow(memory) {
  const row = el('div', 'memory');
  row.dataset.id = memory.id;
  row.tabIndex = 0;
  row.classList.toggle('off', !memory.active);
  row.classList.toggle('focused', state.selectedMemory === memory.id ||
    state.selectedCheckpoint === memory.checkpoint.id);

  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = 'switch';
  toggle.setAttribute('aria-pressed', String(memory.active));
  toggle.setAttribute('aria-label', `${memory.active ? 'Switch off' : 'Switch on'} memory ${memory.id}`);
  toggle.append(el('span', 'dot'));
  toggle.append(el('span', null, memory.active ? 'Active' : 'Off'));
  toggle.addEventListener('click', (event) => {
    event.stopPropagation();
    toggleMemory(memory.id, !memory.active);
  });

  const body = el('div', 'memory-body');
  body.append(el('p', 'memory-text', memory.text));

  const meta = el('div', 'memory-meta');
  meta.append(el('span', 'kind', memory.kind));
  meta.append(el('span', null, memory.checkpoint.id));
  meta.append(el('span', null, memory.session.id));
  meta.append(el('span', null, memory.agent.id));
  for (const skill of memory.skills) meta.append(el('span', null, skill));
  body.append(meta);

  row.append(toggle, body);
  row.addEventListener('click', (event) => {
    if (event.target.closest('.switch')) return;
    selectMemory(memory.id);
  });
  row.addEventListener('keydown', (event) => {
    if (event.target !== row) return;
    if (event.key === ' ' || event.key === 'Enter') {
      event.preventDefault();
      toggleMemory(memory.id, !memory.active);
    }
  });
  return row;
}

function renderGraph() {
  els.graph.replaceChildren();
  if (!state.graph.nodes.length) {
    els.graphEmpty.hidden = false;
    els.graphEmpty.textContent = 'No graph data.';
    return;
  }
  els.graphEmpty.hidden = true;

  const width = Math.max(320, Math.round(els.graph.clientWidth || 900));
  const height = Math.max(360, Math.round(els.graph.clientHeight || 620));
  els.graph.setAttribute('viewBox', `0 0 ${width} ${height}`);
  ensureLayout(width, height);

  const edgeLayer = svgEl('g', { class: 'edges' });
  const nodeLayer = svgEl('g', { class: 'nodes' });

  for (const edge of state.graph.edges) {
    const source = state.layout[edge.source];
    const target = state.layout[edge.target];
    if (!source || !target) continue;
    const line = svgEl('line', {
      class: 'edge',
      x1: source.x, y1: source.y, x2: target.x, y2: target.y,
    });
    line.dataset.source = edge.source;
    line.dataset.target = edge.target;
    line.dataset.type = edge.type;
    edgeLayer.append(line);
  }

  for (const node of state.graph.nodes) {
    const point = state.layout[node.id];
    if (!point) continue;
    const group = svgEl('g', {
      class: `node kind-${node.kind}${node.label === 'Memory' ? ' memory' : ''}${node.label === 'Memory' && !node.active ? ' inactive' : ''}`,
      transform: `translate(${point.x.toFixed(2)}, ${point.y.toFixed(2)})`,
      tabindex: '0',
      role: 'button',
    });
    group.dataset.id = node.id;
    group.dataset.label = node.label;

    const shape = makeShape(node);
    group.append(shape);

    const label = nodeLabel(node);
    if (label) {
      const text = svgEl('text', { class: 'label', y: shapeRadius(node) + 11 });
      text.textContent = truncate(label, node.label === 'Memory' ? 26 : 18);
      group.append(text);
    }

    const title = svgEl('title');
    title.textContent = `${node.label} · ${node.id}\n${node.text || ''}`;
    group.append(title);

    group.addEventListener('click', (event) => {
      event.stopPropagation();
      if (node.label === 'Memory') selectMemory(node.id);
      else if (node.label === 'Checkpoint') selectCheckpoint(node.id);
      else selectNode(node.id);
    });
    group.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        if (node.label === 'Memory') selectMemory(node.id);
        else if (node.label === 'Checkpoint') selectCheckpoint(node.id);
        else selectNode(node.id);
      }
    });

    nodeLayer.append(group);
  }

  els.graph.append(edgeLayer, nodeLayer);
  renderLegend();
  applyGraphSelection();
}

function renderLegend() {
  els.legend.replaceChildren();
  const items = [
    ['decision', 'var(--on)', ''],
    ['fact', 'var(--link)', ''],
    ['error note', 'var(--reset)', ''],
    ['session', 'var(--muted)', ''],
    ['commit', 'var(--amber)', 'square'],
    ['skill', 'var(--violet)', 'diamond'],
  ];
  for (const [label, color, shape] of items) {
    const span = el('span');
    const dot = document.createElement('i');
    dot.style.background = color;
    if (shape) dot.className = shape;
    span.append(dot, document.createTextNode(label));
    els.legend.append(span);
  }
}

function renderEvents() {
  els.eventList.replaceChildren();
  const events = state.events || [];
  els.eventCount.textContent = events.length ? `${events.length} recent` : '';
  if (!events.length) {
    els.eventList.append(el('li', null, 'No events yet. Reset or toggle a memory.'));
    return;
  }
  for (const event of events) {
    const item = document.createElement('li');
    const kind = el('span', `kind ${event.kind}`, event.kind);
    const detail = el(
      'span',
      null,
      `${formatTime(event.at)} · ${event.note}${event.affected?.length ? ` · ${event.affected.length} memories` : ''}`
    );
    item.append(kind, detail);
    els.eventList.append(item);
  }
}

function renderSuggestions() {
  els.suggestions.replaceChildren();
  for (const suggestion of state.suggestions) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'suggestion';
    button.textContent = suggestion.question;
    button.title = suggestion.note || '';
    button.addEventListener('click', () => {
      state.agent = suggestion.agent || 'main';
      els.agentFilter.value = state.agent;
      state.question = suggestion.question;
      els.question.value = suggestion.question;
      renderMemories();
      applyGraphSelection();
      askQuestion();
    });
    els.suggestions.append(button);
  }
}

/* ---------- answers ---------- */

async function askQuestion() {
  const question = state.question.trim();
  if (!question) return;
  els.answer.replaceChildren(el('p', 'answer-placeholder', 'Asking…'));
  try {
    const data = await api('/api/ask', {
      method: 'POST',
      body: JSON.stringify({ question, agent: state.agent }),
    });
    els.answer.replaceChildren();
    renderAnswer(data, els.answer);
  } catch (error) {
    els.answer.replaceChildren(el('div', 'error-box', `Query error: ${error.message}`));
  }
}

function renderAnswer(data, container) {
  const head = el('div', 'answer-head');
  const used = el(
    'span',
    `used-count${data.used_count === 0 ? ' zero' : ''}${data.conflict ? ' conflict' : ''}`,
    `Used ${data.used_count} active ${data.used_count === 1 ? 'memory' : 'memories'}`
  );
  head.append(used);
  head.append(el('span', 'agent-chip', `agent: ${data.agent}`));
  if (data.conflict) head.append(el('span', 'agent-chip', 'conflict detected'));
  container.append(head);

  container.append(el('p', 'answer-text', data.answer));

  if (data.used.length) {
    const list = el('ul', 'paths');
    for (const memory of data.used) {
      const item = el('li', 'path');
      item.append(el('span', 'path-text', memory.path));
      item.append(el('span', 'path-note', `· ${memory.checkpoint.summary}`));
      list.append(item);
    }
    container.append(list);
  }
}

/* ---------- selection ---------- */

function selectMemory(id) {
  state.selectedMemory = state.selectedMemory === id ? null : id;
  state.selectedCheckpoint = null;
  state.selectedNode = state.selectedMemory;
  renderSessions();
  renderMemories();
  applyGraphSelection();
  if (state.selectedMemory) {
    requestAnimationFrame(() => {
      const row = els.memoryList.querySelector(`.memory[data-id="${cssEscape(id)}"]`);
      row?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    });
  }
}

function selectCheckpoint(id) {
  state.selectedCheckpoint = state.selectedCheckpoint === id ? null : id;
  state.selectedMemory = null;
  state.selectedNode = state.selectedCheckpoint;
  renderSessions();
  renderMemories();
  applyGraphSelection();
  if (state.selectedCheckpoint) {
    requestAnimationFrame(() => {
      const row = els.memoryList.querySelector('.memory.focused');
      row?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    });
  }
}

function selectNode(id) {
  state.selectedNode = state.selectedNode === id ? null : id;
  state.selectedMemory = null;
  state.selectedCheckpoint = null;
  renderSessions();
  renderMemories();
  applyGraphSelection();
}

function applyGraphSelection() {
  const focus = focusSet();
  const visible = new Set(visibleMemories().map((memory) => memory.id));
  const hiddenMemories = new Set(
    state.memories.filter((memory) => !visible.has(memory.id)).map((memory) => memory.id)
  );

  for (const group of $$('.node', els.graph)) {
    const id = group.dataset.id;
    const isMemory = group.dataset.label === 'Memory';
    const dimmed = (focus && !focus.has(id)) || (isMemory && !visible.has(id));
    group.classList.toggle('dim', Boolean(dimmed));
    group.classList.toggle('selected', id === state.selectedMemory || id === state.selectedCheckpoint);
  }

  for (const edge of $$('.edge', els.graph)) {
    const inFocus = focus && focus.has(edge.dataset.source) && focus.has(edge.dataset.target);
    const hidden = hiddenMemories.has(edge.dataset.source) || hiddenMemories.has(edge.dataset.target);
    edge.classList.toggle('hot', Boolean(inFocus));
    edge.classList.toggle('dim', Boolean((focus && !inFocus) || hidden));
  }

  if (state.selectedMemory) {
    const memory = state.memories.find((item) => item.id === state.selectedMemory);
    els.graphHint.textContent = memory ? `${memory.id} · ${memory.kind}` : 'click a node to trace it';
  } else if (state.selectedCheckpoint) {
    const checkpoint = state.sessions.flatMap((session) => session.checkpoints || [])
      .find((item) => item.id === state.selectedCheckpoint);
    els.graphHint.textContent = checkpoint ? `${checkpoint.id} · ${checkpoint.summary}` : 'click a node to trace it';
  } else if (state.selectedNode) {
    const node = state.graph.nodes.find((item) => item.id === state.selectedNode);
    els.graphHint.textContent = node ? `${node.label} · ${truncate(node.text || node.id, 36)}` : 'click a node to trace it';
  } else {
    els.graphHint.textContent = 'click a node to trace it';
  }
}

function focusSet() {
  if (!state.selectedNode) return null;
  const start = state.graph.nodes.find((node) => node.id === state.selectedNode);
  if (!start) return null;
  const depth = start.label === 'Memory' ? 1 : 2;
  const set = new Set([start.id]);

  for (let step = 0; step < depth; step += 1) {
    const add = [];
    for (const edge of state.graph.edges) {
      if (!FOCUS_EDGE_TYPES.has(edge.type)) continue;
      if (set.has(edge.source) && !set.has(edge.target)) add.push(edge.target);
      if (set.has(edge.target) && !set.has(edge.source)) add.push(edge.source);
    }
    for (const id of add) set.add(id);
  }

  if (start.label === 'Memory') {
    for (const node of state.graph.nodes) {
      if (node.label === 'Memory' && node.id !== start.id) set.delete(node.id);
    }
  }

  for (const edge of state.graph.edges) {
    if (edge.type === 'USED_SKILL' && set.has(edge.source)) set.add(edge.target);
    if (edge.type === 'CHANGED' && set.has(edge.source)) set.add(edge.target);
  }
  return set;
}

/* ---------- toggles, reset, undo ---------- */

async function toggleMemory(id, active) {
  try {
    const result = await api('/api/toggle', {
      method: 'POST',
      body: JSON.stringify({ id, active }),
    });
    applySnapshot(result.snapshot);
    await askQuestion();
    if (!els.compareModal.hidden) runCompare();
  } catch (error) {
    els.answer.replaceChildren(el('div', 'error-box', `Toggle failed: ${error.message}`));
  }
}

async function resetAll() {
  const ok = window.confirm(
    'Reset all memories? Nothing is deleted. Every memory is switched off and the reset is recorded.'
  );
  if (!ok) return;
  try {
    const result = await api('/api/reset', { method: 'POST', body: '{}' });
    state.resetPrevious = result.previous_active || [];
    applySnapshot(result.snapshot);
    showBanner(state.resetPrevious.length);
    await askQuestion();
    if (!els.compareModal.hidden) runCompare();
  } catch (error) {
    els.answer.replaceChildren(el('div', 'error-box', `Reset failed: ${error.message}`));
  }
}

function showBanner(count) {
  els.banner.hidden = false;
  els.bannerText.textContent = `${count} ${count === 1 ? 'memory' : 'memories'} switched off. Nothing is deleted.`;
  els.undoBtn.disabled = count === 0;
  let remaining = 30;
  els.undoBtn.textContent = `Undo (${remaining}s)`;
  clearInterval(state.undoTimer);
  state.undoTimer = setInterval(() => {
    remaining -= 1;
    if (remaining <= 0) {
      hideBanner();
      return;
    }
    els.undoBtn.textContent = `Undo (${remaining}s)`;
  }, 1000);
}

function hideBanner() {
  els.banner.hidden = true;
  clearInterval(state.undoTimer);
  state.undoTimer = null;
  state.resetPrevious = null;
}

async function undoReset() {
  if (!state.resetPrevious?.length) return;
  try {
    const result = await api('/api/restore', {
      method: 'POST',
      body: JSON.stringify({ ids: state.resetPrevious }),
    });
    applySnapshot(result.snapshot);
    hideBanner();
    await askQuestion();
    if (!els.compareModal.hidden) runCompare();
  } catch (error) {
    els.bannerText.textContent = `Undo failed: ${error.message}`;
  }
}

/* ---------- compare ---------- */

function openCompare() {
  els.compareQuestion.value = state.question;
  populateCompareMemories();
  els.compareModal.hidden = false;
  runCompare();
  requestAnimationFrame(() => els.compareQuestion.focus());
}

function closeCompare() {
  els.compareModal.hidden = true;
  els.compareBtn.focus();
}

function populateCompareMemories() {
  const previous = els.compareMemory.value || 'm-ck-2-1';
  els.compareMemory.replaceChildren();
  const memories = memoriesForAgent();
  for (const memory of memories) {
    const option = document.createElement('option');
    option.value = memory.id;
    option.textContent = `${memory.kind} · ${truncate(memory.text, 64)}`;
    els.compareMemory.append(option);
  }
  const ids = new Set(memories.map((memory) => memory.id));
  const fallback = memories.find((memory) => memory.kind === 'decision')?.id || memories[0]?.id || '';
  els.compareMemory.value = ids.has(previous) ? previous : fallback;
}

async function runCompare() {
  const question = els.compareQuestion.value.trim() || state.question;
  const memoryId = els.compareMemory.value;
  for (const column of [els.colFresh, els.colOne, els.colFull]) {
    column.replaceChildren();
    const header = el('header');
    header.append(el('span', 'col-kicker', 'Compare'));
    column.append(header, el('p', 'answer-placeholder', 'Comparing…'));
  }
  if (!question) return;
  try {
    const data = await api('/api/compare', {
      method: 'POST',
      body: JSON.stringify({ question, agent: state.agent, memory_id: memoryId }),
    });
    state.compare = data;
    renderCompareColumn(els.colFresh, 'Fresh', data.fresh, data);
    renderCompareColumn(els.colOne, 'One memory', data.one, data);
    renderCompareColumn(els.colFull, 'Full set', data.full, data);
  } catch (error) {
    for (const column of [els.colFresh, els.colOne, els.colFull]) {
      column.replaceChildren(el('div', 'error-box', `Compare failed: ${error.message}`));
    }
  }
}

function renderCompareColumn(column, kicker, data, all) {
  column.replaceChildren();
  const header = el('header');
  header.append(el('span', 'col-kicker', kicker));
  header.append(el('h3', null, `${data.active_count} active`));
  column.append(header);

  const body = el('div', 'compare-body');
  renderAnswer(data, body);
  column.append(body);

  const different = data.answer !== all.full.answer;
  column.classList.toggle('diff', different);
}

/* ---------- data helpers ---------- */

function memoriesForAgent() {
  const scope = agentScope(state.agent);
  return state.memories.filter((memory) => scope.has(memory.agent.id));
}

function visibleMemories() {
  const scope = agentScope(state.agent);
  return state.memories.filter((memory) => {
    if (!scope.has(memory.agent.id)) return false;
    if (state.skill && !memory.skills.includes(state.skill)) return false;
    return true;
  });
}

function agentScope(agentId) {
  const ids = new Set([agentId]);
  const agent = state.agents.find((item) => item.id === agentId);
  if (agent?.parent_id) ids.add(agent.parent_id);
  return ids;
}

function populateAgents() {
  els.agentFilter.replaceChildren();
  for (const agent of state.agents) {
    const option = document.createElement('option');
    option.value = agent.id;
    option.textContent = agent.is_subagent ? `${agent.name} (subagent)` : agent.name;
    els.agentFilter.append(option);
  }
  const ids = new Set(state.agents.map((agent) => agent.id));
  state.agent = ids.has('main') ? 'main' : (state.agents[0]?.id || 'main');
  els.agentFilter.value = state.agent;
}

function populateSkills() {
  const skills = [...new Set(state.memories.flatMap((memory) => memory.skills))].sort();
  els.skillFilter.replaceChildren();
  const all = document.createElement('option');
  all.value = '';
  all.textContent = 'All skills';
  els.skillFilter.append(all);
  for (const skill of skills) {
    const option = document.createElement('option');
    option.value = skill;
    option.textContent = skill;
    els.skillFilter.append(option);
  }
}

/* ---------- layout ---------- */

function ensureLayout(width = 900, height = 620) {
  const key = `${width}x${height}|` + state.graph.nodes.map((node) => node.id).sort().join('|');
  if (key !== state.layoutKey) {
    state.layout = computeLayout(state.graph.nodes, state.graph.edges, width, height);
    state.layoutKey = key;
  }
}

function computeLayout(nodes, edges, width, height) {
  const pad = 40;
  const random = lcg(0x5eed1234);

  // Seed one column per label so the graph reads left-to-right:
  // session -> checkpoint -> memory, with commits/files on the right.
  const columns = {
    Session: [0.10, 0.18, 0.72],
    Checkpoint: [0.29, 0.12, 0.88],
    Memory: [0.66, 0.12, 0.88],
    Commit: [0.92, 0.15, 0.80],
    File: [0.975, 0.20, 0.85],
    Skill: [0.18, 0.86, 0.95],
    Agent: [0.52, 0.07, 0.13],
  };
  const groups = new Map();
  for (const node of nodes) {
    if (!groups.has(node.label)) groups.set(node.label, []);
    groups.get(node.label).push(node);
  }

  const positions = new Map();
  for (const [label, group] of groups) {
    const [fx, ftop, fbottom] = columns[label] || [0.5, 0.15, 0.85];
    const x = fx * width;
    const top = ftop * height;
    const bottom = fbottom * height;
    group.sort((a, b) => String(a.id).localeCompare(String(b.id)));
    group.forEach((node, index) => {
      const y = group.length === 1
        ? (top + bottom) / 2
        : top + (index * (bottom - top)) / (group.length - 1);
      const seedX = x + (random() - 0.5) * 14;
      const seedY = y + (random() - 0.5) * 10;
      positions.set(node.id, {
        x: seedX,
        y: seedY,
        homeX: seedX,
        homeY: seedY,
        vx: 0,
        vy: 0,
      });
    });
  }

  const springs = edges
    .map((edge) => [positions.get(edge.source), positions.get(edge.target)])
    .filter(([a, b]) => a && b);

  for (let tick = 0; tick < 260; tick += 1) {
    const points = [...positions.values()];
    for (let i = 0; i < points.length; i += 1) {
      for (let j = i + 1; j < points.length; j += 1) {
        const a = points[i];
        const b = points[j];
        let dx = b.x - a.x;
        let dy = b.y - a.y;
        let distance2 = dx * dx + dy * dy;
        if (distance2 < 1) {
          dx = random() - 0.5;
          dy = random() - 0.5;
          distance2 = dx * dx + dy * dy;
        }
        const distance = Math.sqrt(distance2);
        const force = Math.min(1.6, 900 / distance2);
        const fx = (dx / distance) * force;
        const fy = (dy / distance) * force;
        a.vx -= fx;
        a.vy -= fy;
        b.vx += fx;
        b.vy += fy;
      }
    }

    for (const [a, b] of springs) {
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const distance = Math.hypot(dx, dy) || 1;
      const force = (distance - 120) * 0.006;
      const fx = (dx / distance) * force;
      const fy = (dy / distance) * force;
      a.vx += fx;
      a.vy += fy;
      b.vx -= fx;
      b.vy -= fy;
    }

    for (const node of nodes) {
      const point = positions.get(node.id);
      point.vx += (point.homeX - point.x) * 0.02;
      point.vy += (point.homeY - point.y) * 0.012;
      point.vx *= 0.84;
      point.vy *= 0.84;
      point.x = Math.max(pad, Math.min(width - pad, point.x + point.vx));
      point.y = Math.max(pad, Math.min(height - pad, point.y + point.vy));
    }
  }

  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (const point of positions.values()) {
    minX = Math.min(minX, point.x);
    minY = Math.min(minY, point.y);
    maxX = Math.max(maxX, point.x);
    maxY = Math.max(maxY, point.y);
  }
  const scale = Math.min(
    (width - pad * 2) / Math.max(1, maxX - minX),
    (height - pad * 2) / Math.max(1, maxY - minY),
    1.25
  );
  const layout = {};
  for (const [id, point] of positions) {
    layout[id] = {
      x: pad + (point.x - minX) * scale,
      y: pad + (point.y - minY) * scale,
    };
  }
  return layout;
}

function lcg(seed) {
  let value = seed >>> 0;
  return () => {
    value = (value * 1664525 + 1013904223) >>> 0;
    return value / 4294967296;
  };
}

/* ---------- SVG helpers ---------- */

function svgEl(tag, attributes = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  return node;
}

function makeShape(node) {
  if (node.label === 'Commit' || node.label === 'File') {
    const size = node.label === 'Commit' ? 10 : 7;
    return svgEl('rect', {
      class: 'shape',
      x: -size / 2,
      y: -size / 2,
      width: size,
      height: size,
      rx: 1,
    });
  }
  if (node.label === 'Skill') {
    const r = 7;
    return svgEl('polygon', {
      class: 'shape',
      points: `0,${-r} ${r},0 0,${r} ${-r},0`,
    });
  }
  return svgEl('circle', { class: 'shape', r: shapeRadius(node) });
}

function shapeRadius(node) {
  if (node.label === 'Memory') return node.active ? 7 : 6;
  if (node.label === 'Session') return 10;
  if (node.label === 'Agent') return 8;
  if (node.label === 'Checkpoint') return 4.5;
  return 6;
}

function nodeLabel(node) {
  if (node.label === 'Checkpoint' || node.label === 'File') return '';
  if (node.label === 'Commit' || node.label === 'Skill') return '';
  if (node.label === 'Memory') return node.text;
  if (node.label === 'Session') return node.text;
  if (node.label === 'Agent') return node.text;
  return node.text || node.id;
}

/* ---------- formatting ---------- */

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function truncate(text, length) {
  const value = String(text || '');
  return value.length > length ? `${value.slice(0, length - 1)}…` : value;
}

function formatDay(value) {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

function formatTime(value) {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
}

function isTyping(target) {
  if (!(target instanceof HTMLElement)) return false;
  return ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName) || target.isContentEditable;
}

function cssEscape(value) {
  if (window.CSS?.escape) return CSS.escape(value);
  return String(value).replace(/["\\]/g, '\\$&');
}

function showFatal(message) {
  els.graphEmpty.hidden = false;
  els.graphEmpty.textContent = `Could not load the store: ${message}`;
  els.answer.replaceChildren(el('div', 'error-box', `Could not load: ${message}`));
  els.memoryList.replaceChildren(el('div', 'error-box', `Could not load: ${message}`));
  els.status.textContent = 'error';
}

/* ---------- theme ---------- */

function applySavedTheme() {
  const saved = localStorage.getItem('memory-dial-theme');
  if (saved === 'dark' || saved === 'light') {
    document.documentElement.dataset.theme = saved;
  }
  updateThemeButton();
}

function toggleTheme() {
  const current = document.documentElement.dataset.theme ||
    (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  const next = current === 'dark' ? 'light' : 'dark';
  document.documentElement.dataset.theme = next;
  localStorage.setItem('memory-dial-theme', next);
  updateThemeButton();
}

function updateThemeButton() {
  const current = document.documentElement.dataset.theme ||
    (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  els.themeBtn.textContent = current === 'dark' ? 'Light' : 'Dark';
}
