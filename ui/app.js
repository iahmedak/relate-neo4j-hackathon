'use strict';

/* Memory Dial UI. No framework, no build step.
   The center of the page is the answer path: memory -> checkpoint -> session
   -> agent, plus the commits the memory informed. The provenance map shows the
   selected path only; the full graph is a deliberate, separate view. */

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
  sessionCount: $('#sessionCount'),
  graph: $('#graph'),
  graphEmpty: $('#graphEmpty'),
  graphHint: $('#graphHint'),
  legend: $('#legend'),
  fullGraphBtn: $('#fullGraphBtn'),
  fullGraphModal: $('#graphModal'),
  fullGraph: $('#fullGraph'),
  fullGraphHint: $('#fullGraphHint'),
  fullGraphDetail: $('#fullGraphDetail'),
  fullLegend: $('#fullLegend'),
  closeFullGraph: $('#closeFullGraph'),
  memoryList: $('#memoryList'),
  memoryCount: $('#memoryCount'),
  agentFilter: $('#agentFilter'),
  skillFilter: $('#skillFilter'),
  askForm: $('#askForm'),
  question: $('#question'),
  suggestions: $('#suggestions'),
  answer: $('#answer'),
  noteBody: $('#noteBody'),
  notePath: $('#notePath'),
  memorySearch: $('#memorySearch'),
  statusbarLeft: $('#statusbarLeft'),
  statusbarRight: $('#statusbarRight'),
  eventsBox: $('#eventsBox'),
  ribbonVault: $('#ribbonVault'),
  ribbonAsk: $('#ribbonAsk'),
  ribbonGraph: $('#ribbonGraph'),
  ribbonCompare: $('#ribbonCompare'),
  ribbonEvents: $('#ribbonEvents'),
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
  query: '',
  question: '',
  answer: null,
  selectedMemory: null,
  selectedCheckpoint: null,
  selectedNode: null,
  askToken: 0,
  resetPrevious: null,
  undoTimer: null,
};

const KIND_LABELS = {
  decision: 'Decisions',
  fact: 'Facts',
  error_note: 'Error notes',
};

const FULL_GRAPH_COLUMNS = {
  Agent: { x: 0.5, top: 0.09, bottom: 0.135, title: 'AGENT' },
  Session: { x: 0.07, top: 0.22, bottom: 0.58, title: 'SESSION' },
  Skill: { x: 0.17, top: 0.72, bottom: 0.88, title: 'SKILL' },
  Checkpoint: { x: 0.245, top: 0.2, bottom: 0.88, title: 'CHECKPOINT' },
  Memory: { x: 0.44, top: 0.2, bottom: 0.88, title: 'MEMORY' },
  Commit: { x: 0.66, top: 0.2, bottom: 0.88, title: 'COMMIT' },
  File: { x: 0.84, top: 0.2, bottom: 0.86, title: 'FILE' },
};

/* ---------- boot ---------- */

document.addEventListener('DOMContentLoaded', init);

function init() {
  applySavedTheme();
  bindEvents();
  loadBootstrap().catch((error) => showFatal(error.message));
}

function bindEvents() {
  els.askForm.addEventListener('submit', (event) => {
    event.preventDefault();
    state.question = els.question.value.trim();
    if (!state.question) return;
    state.selectedMemory = null;
    state.selectedCheckpoint = null;
    askQuestion();
  });

  els.agentFilter.addEventListener('change', () => {
    state.agent = els.agentFilter.value || 'main';
    state.selectedMemory = null;
    state.selectedCheckpoint = null;
    state.selectedNode = null;
    renderSessions();
    renderMemories();
    renderNote();
    renderMiniGraph();
    if (!els.compareModal.hidden) populateCompareMemories();
    askQuestion();
  });

  els.skillFilter.addEventListener('change', () => {
    state.skill = els.skillFilter.value;
    renderMemories();
  });

  els.memorySearch.addEventListener('input', () => {
    state.query = els.memorySearch.value.trim().toLowerCase();
    renderMemories();
  });

  els.ribbonVault.addEventListener('click', () => {
    els.sessionList.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    els.sessionList.querySelector('.tick')?.focus({ preventScroll: true });
  });
  els.ribbonAsk.addEventListener('click', () => {
    els.question.scrollIntoView({ behavior: 'smooth', block: 'center' });
    els.question.focus();
  });
  els.ribbonGraph.addEventListener('click', openFullGraph);
  els.ribbonCompare.addEventListener('click', openCompare);
  els.ribbonEvents.addEventListener('click', () => {
    els.eventsBox.open = !els.eventsBox.open;
    if (els.eventsBox.open) els.eventList.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  });

  els.resetBtn.addEventListener('click', resetAll);
  els.undoBtn.addEventListener('click', undoReset);
  els.compareBtn.addEventListener('click', openCompare);
  els.closeCompare.addEventListener('click', closeCompare);
  els.runCompare.addEventListener('click', runCompare);
  els.themeBtn.addEventListener('click', toggleTheme);
  els.fullGraphBtn.addEventListener('click', openFullGraph);
  els.closeFullGraph.addEventListener('click', closeFullGraph);

  els.fullGraphModal.addEventListener('click', (event) => {
    if (event.target === els.fullGraphModal) closeFullGraph();
  });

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

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Tab') {
      const modal = !els.fullGraphModal.hidden
        ? els.fullGraphModal
        : (!els.compareModal.hidden ? els.compareModal : null);
      if (modal) trapFocus(event, modal);
    }
    if (event.key === 'Escape') {
      if (!els.fullGraphModal.hidden) closeFullGraph();
      else if (!els.compareModal.hidden) closeCompare();
      else if (!els.banner.hidden) hideBanner();
    }
    if ((event.key === 'r' || event.key === 'R') && !isTyping(event.target)) {
      if (!els.compareModal.hidden || !els.fullGraphModal.hidden) return;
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

  if (state.store) {
    els.status.title = `${state.store.path} · ${state.store.mode} · ${formatBytes(state.store.bytes)}`;
  }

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

  if (state.selectedMemory && !state.memories.some((memory) => memory.id === state.selectedMemory)) {
    state.selectedMemory = null;
    state.selectedCheckpoint = null;
  }

  renderStatus();
  renderSessions();
  renderMemories();
  renderNote();
  renderEvents();
  renderMiniGraph();
  if (!els.fullGraphModal.hidden) renderFullGraph();
}

function renderStatus() {
  if (!state.status) {
    els.status.textContent = 'Loading…';
    els.status.classList.remove('has-active');
    els.statusbarRight.textContent = 'Loading…';
    return;
  }
  const { active, inactive } = state.status;
  els.status.textContent = `${active} active · ${inactive} off`;
  els.status.classList.toggle('has-active', active > 0);
  const store = state.store ? ` · ${formatBytes(state.store.bytes)}` : '';
  els.statusbarRight.textContent = `${active} active · ${inactive} off · Relate graph DB${store}`;
}

function renderSessions() {
  const scrollTop = els.sessionList.scrollTop;
  const focusKey = focusedKey(els.sessionList);
  els.sessionList.replaceChildren();
  els.sessionCount.textContent = `${state.sessions.length} total`;

  if (!state.sessions.length) {
    els.sessionList.append(el('p', 'answer-placeholder', 'No sessions in the store.'));
    return;
  }

  for (const session of state.sessions) {
    const card = el('div', 'session');
    const head = el('div', 'session-head');
    const titleWrap = el('span', 'session-title-wrap');
    titleWrap.append(el('span', 'folder-chevron', '▸'));
    titleWrap.append(el('span', 'session-title', session.title || session.id));
    head.append(titleWrap);
    head.append(el('span', 'session-date', formatDay(session.started_at)));
    head.addEventListener('click', () => selectSession(session.id));
    card.append(head);

    const inSession = state.memories.filter((memory) => memory.session.id === session.id);
    const onCount = inSession.filter((memory) => memory.active).length;
    card.append(
      el(
        'div',
        'session-meta',
        `${(session.checkpoints || []).length} checkpoints · ${inSession.length} notes · ${onCount} on`
      )
    );

    const ticks = el('div', 'ticks');
    for (const checkpoint of session.checkpoints || []) {
      const tick = document.createElement('button');
      tick.type = 'button';
      tick.className = 'tick';
      tick.dataset.checkpoint = checkpoint.id;
      tick.dataset.focusKey = `checkpoint:${checkpoint.id}`;
      tick.setAttribute('aria-pressed', String(state.selectedCheckpoint === checkpoint.id));
      tick.title = `${checkpoint.id} · ${checkpoint.summary}`;
      tick.append(el('span', null, checkpoint.summary));
      tick.addEventListener('click', () => selectCheckpoint(checkpoint.id));
      ticks.append(tick);
    }
    card.append(ticks);
    els.sessionList.append(card);
  }
  els.sessionList.scrollTop = scrollTop;
  restoreFocus(els.sessionList, focusKey);
}

function renderMemories() {
  const scrollTop = els.memoryList.scrollTop;
  const focusKey = focusedKey(els.memoryList);
  els.memoryList.replaceChildren();
  const visible = visibleMemories();
  const active = visible.filter((memory) => memory.active).length;
  els.memoryCount.textContent = `${visible.length} shown · ${active} on`;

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

    for (const memory of group) section.append(memoryRow(memory));
    els.memoryList.append(section);
  }
  els.memoryList.scrollTop = scrollTop;
  restoreFocus(els.memoryList, focusKey);
}

function memoryRow(memory) {
  const row = el('div', 'memory');
  row.dataset.id = memory.id;
  row.dataset.focusKey = `memory:${memory.id}`;
  row.tabIndex = 0;
  row.classList.toggle('off', !memory.active);
  row.classList.toggle('focused', state.selectedMemory === memory.id);

  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = 'switch';
  toggle.dataset.focusKey = `switch:${memory.id}`;
  toggle.setAttribute('role', 'switch');
  toggle.setAttribute('aria-checked', String(memory.active));
  toggle.setAttribute('aria-label', `${memory.active ? 'Switch off' : 'Switch on'} memory ${memory.id}`);
  toggle.append(el('span', 'knob'));
  toggle.addEventListener('click', (event) => {
    event.stopPropagation();
    toggleMemory(memory.id, !memory.active);
  });

  const body = el('div', 'memory-body');
  const top = el('div', 'memory-top');
  top.append(el('span', `kind-tag ${memory.kind}`, memory.kind.replace('_', ' ')));
  top.append(el('span', 'memory-id', memory.id));
  body.append(top);
  body.append(el('p', 'memory-text', memory.text));

  const meta = [memory.checkpoint.id, memory.session.id, memory.agent.id, ...memory.skills];
  const metaLine = el('div', 'memory-meta', meta.join(' · '));
  metaLine.title = meta.join(' · ');
  body.append(metaLine);

  row.append(toggle, body);
  row.addEventListener('click', (event) => {
    if (event.target.closest('.switch')) return;
    selectMemory(memory.id, { reveal: true });
  });
  row.addEventListener('keydown', (event) => {
    if (event.target !== row) return;
    if (event.key === 'Enter') {
      event.preventDefault();
      selectMemory(memory.id, { reveal: true });
    } else if (event.key === ' ') {
      event.preventDefault();
      toggleMemory(memory.id, !memory.active);
    }
  });
  return row;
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
    detail.title = event.note || '';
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
      askQuestion();
    });
    els.suggestions.append(button);
  }
}

/* ---------- answers ---------- */

async function askQuestion() {
  const question = state.question.trim();
  if (!question) return;

  const token = ++state.askToken;
  els.answer.replaceChildren(loadingBlock());

  try {
    const data = await api('/api/ask', {
      method: 'POST',
      body: JSON.stringify({ question, agent: state.agent }),
    });
    if (token !== state.askToken) return;

    state.answer = data;
    if (data.used.length) {
      const usedIds = new Set(data.used.map((memory) => memory.id));
      if (!state.selectedMemory || !usedIds.has(state.selectedMemory)) {
        state.selectedMemory = data.used[0].id;
        state.selectedCheckpoint = data.used[0].checkpoint.id;
      }
      state.selectedNode = state.selectedMemory;
    }

    renderAnswer(data);
    renderSessions();
    renderMemories();
    renderNote();
    renderMiniGraph();
    revealFocusedMemory();
  } catch (error) {
    if (token !== state.askToken) return;
    els.answer.replaceChildren(el('div', 'error-box', `Query error: ${error.message}`));
  }
}

function renderAnswer(data) {
  els.answer.replaceChildren();

  const meta = el('div', 'answer-meta');
  meta.append(el('span', 'answer-kicker', 'Answer'));
  const used = el(
    'span',
    `used-count${data.used_count === 0 ? ' zero' : ''}${data.conflict ? ' conflict' : ''}`,
    data.used_count === 0
      ? 'No active memory used'
      : `Used ${data.used_count} active ${data.used_count === 1 ? 'memory' : 'memories'}`
  );
  meta.append(used);
  meta.append(el('span', 'agent-chip', `agent: ${data.agent}`));
  if (data.conflict) meta.append(el('span', 'conflict-chip', 'Conflict'));
  els.answer.append(meta);

  if (data.conflict) {
    const pairs = (data.conflicts || [])
      .map((conflict) => `${conflict.new} supersedes ${conflict.old}`)
      .join(', ');
    els.answer.append(
      el(
        'p',
        'conflict-note',
        `Conflicting memories are both switched on: ${pairs}. The newer one wins, but the dial is lying to the agent.`
      )
    );
  }

  if (!data.used.length) {
    els.answer.append(el('p', 'answer-text', data.answer));
    return;
  }

  const statements = el('ul', 'answer-statements');
  for (const memory of data.used) {
    const item = el('li', 'statement');
    const head = el('div', 'statement-head');
    head.append(el('span', `kind-tag ${memory.kind}`, memory.kind.replace('_', ' ')));
    head.append(el('span', 'statement-id', memory.id));
    item.append(head);
    item.append(el('p', 'answer-text', memory.text));

    const source = el(
      'p',
      'statement-source',
      `${memory.checkpoint.id} · ${memory.checkpoint.summary} · ${memory.session.id}`
    );
    source.title = `${memory.path} · informed ${memory.informed_commits.length} commit(s)`;
    item.append(source);
    statements.append(item);
  }
  els.answer.append(statements);

  const pathHero = el('section', 'path-hero');
  const pathHead = el('div', 'path-hero-head');
  const pathHeadCopy = el('div');
  pathHeadCopy.append(el('p', 'eyebrow', 'Answer paths'));
  pathHead.append(pathHeadCopy);
  pathHead.append(el('p', 'path-hero-note', 'Every answer carries its graph path. Click one to trace it.'));
  pathHero.append(pathHead);

  const list = el('div', 'path-list');
  data.used.forEach((memory, index) => list.append(pathCard(memory, index)));
  pathHero.append(list);
  els.answer.append(pathHero);
}

function pathCard(memory, index) {
  const card = el('article', `path-card${state.selectedMemory === memory.id ? ' selected' : ''}`);
  card.dataset.memory = memory.id;
  card.tabIndex = 0;
  card.setAttribute('role', 'button');
  card.setAttribute('aria-label', `Trace answer path for ${memory.id}`);

  const head = el('div', 'path-card-head');
  head.append(el('span', 'path-index', String(index + 1).padStart(2, '0')));
  head.append(el('span', `kind-tag ${memory.kind}`, memory.kind.replace('_', ' ')));
  head.append(el('span', 'path-id', memory.path));
  head.append(el('span', 'path-trace-btn', 'Trace'));
  card.append(head);

  const trace = el('ol', 'trace');
  for (const node of memory.path_nodes) {
    const step = el('li', `trace-step step-${node.type.toLowerCase()}`);
    const marker = el('span', 'trace-marker');
    marker.append(el('i'));
    const copy = el('div', 'trace-copy');
    copy.append(el('span', 'trace-type', node.type));
    copy.append(el('code', 'trace-id', node.id));
    copy.append(el('span', 'trace-label', node.label));
    step.append(marker, copy);
    trace.append(step);
  }
  card.append(trace);

  if (memory.informed_commits.length) {
    const commits = el('div', 'trace-commits');
    for (const commit of memory.informed_commits) {
      const chip = el('span', 'commit-chip');
      chip.append(el('code', null, commit.sha.slice(0, 7)));
      chip.append(el('span', null, commit.message));
      chip.title = `${commit.sha} · ${commit.message}`;
      commits.append(chip);
    }
    card.append(commits);
  }

  card.addEventListener('click', () => selectMemory(memory.id, { reveal: true }));
  card.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      selectMemory(memory.id, { reveal: true });
    }
  });
  return card;
}

function loadingBlock() {
  const block = el('div', 'answer-loading');
  block.append(el('span'), el('span'), el('span'));
  return block;
}

/* ---------- note pane (the palace note) ---------- */

function makeSwitch(memory, className) {
  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = className;
  toggle.dataset.focusKey = `switch:${memory.id}`;
  toggle.setAttribute('role', 'switch');
  toggle.setAttribute('aria-checked', String(memory.active));
  toggle.setAttribute(
    'aria-label',
    `${memory.active ? 'Switch off' : 'Switch on'} memory ${memory.id}`
  );
  toggle.append(el('span', 'knob'));
  toggle.addEventListener('click', (event) => {
    event.stopPropagation();
    toggleMemory(memory.id, !memory.active);
  });
  return toggle;
}

function selectAgent(id) {
  state.agent = id;
  els.agentFilter.value = id;
  state.selectedMemory = null;
  state.selectedCheckpoint = null;
  state.selectedNode = null;
  renderSessions();
  renderMemories();
  renderNote();
  renderMiniGraph();
  askQuestion();
}

function renderNote() {
  if (!els.noteBody) return;
  const memory =
    (state.selectedMemory &&
      state.memories.find((item) => item.id === state.selectedMemory)) ||
    focusMemory();

  els.noteBody.replaceChildren();
  els.notePath.replaceChildren();

  if (!memory) {
    els.notePath.append(el('span', null, 'memory-palace'));
    els.noteBody.append(
      el('p', 'answer-placeholder', 'No memory note selected. Pick a note in the vault or ask a question.')
    );
    els.statusbarLeft.textContent = 'Memory Palace';
    return;
  }

  // Breadcrumb: memory-palace / session wing / checkpoint room / note.md
  els.notePath.append(el('span', null, 'memory-palace'));
  const crumbs = [
    { label: memory.session.title || memory.session.id, action: () => selectSession(memory.session.id) },
    { label: memory.checkpoint.summary || memory.checkpoint.id, action: () => selectCheckpoint(memory.checkpoint.id) },
    { label: `${memory.id}.md`, action: null },
  ];
  for (const crumb of crumbs) {
    els.notePath.append(el('span', 'note-path-sep', ' / '));
    if (crumb.action) {
      const button = el('button', 'note-crumb', crumb.label);
      button.type = 'button';
      button.addEventListener('click', crumb.action);
      els.notePath.append(button);
    } else {
      els.notePath.append(el('span', 'note-crumb current', crumb.label));
    }
  }
  els.statusbarLeft.textContent =
    `${memory.session.id} / ${memory.checkpoint.id} / ${memory.id}.md`;

  const head = el('div', 'note-head');
  head.append(el('span', `kind-tag ${memory.kind}`, memory.kind.replace('_', ' ')));
  head.append(el('span', 'memory-id', memory.id));
  head.append(
    el(
      'span',
      `note-status ${memory.active ? 'on' : 'off'}`,
      memory.active ? 'on · agent can use this' : 'off · agent cannot see this'
    )
  );
  head.append(makeSwitch(memory, 'switch note-switch'));
  els.noteBody.append(head);

  els.noteBody.append(el('h3', 'note-title', truncate(memory.text, 96)));

  const properties = el('div', 'frontmatter');
  const rows = [
    ['kind', memory.kind.replace('_', ' ')],
    ['agent', `${memory.agent.name} (${memory.agent.id})`],
    ['checkpoint', `${memory.checkpoint.id} — ${memory.checkpoint.summary}`],
    ['session', `${memory.session.id} — ${memory.session.title || ''}`],
    ['skills', memory.skills.length ? memory.skills.join(', ') : '—'],
    ['informed commits', String((memory.informed_commits || []).length)],
    ['status', memory.active ? 'active' : 'off'],
  ];
  for (const [key, value] of rows) {
    const row = el('div', 'prop');
    row.append(el('span', 'prop-key', key));
    row.append(el('span', 'prop-value', value));
    row.title = value;
    properties.append(row);
  }
  els.noteBody.append(properties);

  els.noteBody.append(el('p', 'note-text', memory.text));

  const links = el('div', 'note-links');
  links.append(el('span', 'note-links-label', 'Links'));
  const wiki = (label, action) => {
    const chip = el('button', 'wiki-link', `[[${label}]]`);
    chip.type = 'button';
    chip.addEventListener('click', action);
    return chip;
  };
  links.append(wiki(memory.session.title || memory.session.id, () => selectSession(memory.session.id)));
  links.append(wiki(memory.checkpoint.summary || memory.checkpoint.id, () => selectCheckpoint(memory.checkpoint.id)));
  links.append(wiki(memory.agent.name, () => selectAgent(memory.agent.id)));
  for (const skill of memory.skills) {
    const chip = el('span', 'wiki-link static', `[[${skill}]]`);
    links.append(chip);
  }
  for (const commit of memory.informed_commits || []) {
    const chip = el('span', 'commit-chip');
    chip.append(el('code', null, commit.sha.slice(0, 7)));
    chip.append(el('span', null, commit.message));
    chip.title = `${commit.sha} · ${commit.message}`;
    links.append(chip);
  }
  els.noteBody.append(links);

  // Variable-length query: memories reachable through checkpoints/sessions.
  const nearby = el('div', 'note-nearby');
  nearby.append(el('span', 'note-links-label', 'Nearby'));
  const slots = el('div', 'nearby-slots', 'Walking 2–4 hops…');
  nearby.append(slots);
  els.noteBody.append(nearby);
  loadLineage(memory, slots, nearby);
}

async function loadLineage(memory, slots, container) {
  try {
    const data = await api(`/api/lineage?id=${encodeURIComponent(memory.id)}`);
    // The note may have changed while the query ran.
    if (state.selectedMemory !== memory.id) return;
    slots.replaceChildren();
    if (!data.nearby.length) {
      slots.append(el('span', 'hint', 'No neighbouring memories.'));
      return;
    }
    for (const row of data.nearby) {
      const chip = el('button', 'nearby-chip');
      chip.type = 'button';
      chip.append(el('span', `hop hop-${row.hops}`, `${row.hops} hops`));
      chip.append(el('span', 'nearby-text', truncate(row.nearby_text, 64)));
      chip.title = `${row.nearby_id} · ${row.via_checkpoints.join(' → ')}`;
      chip.addEventListener('click', () => selectMemory(row.nearby_id, { reveal: true }));
      slots.append(chip);
    }
    container.append(el('span', 'hint', `via ${data.count} path${data.count === 1 ? '' : 's'}`));
  } catch (error) {
    slots.replaceChildren(el('span', 'hint', `Lineage unavailable: ${error.message}`));
  }
}

/* ---------- selection ---------- */

function selectMemory(id, options = {}) {
  const memory = state.memories.find((item) => item.id === id);
  state.selectedMemory = id;
  state.selectedCheckpoint = memory?.checkpoint.id || null;
  state.selectedNode = id;
  renderSessions();
  renderMemories();
  renderNote();
  renderMiniGraph();
  applyPathSelection();
  if (options.reveal) revealFocusedMemory();
}

function selectCheckpoint(id) {
  const memory = visibleMemories().find((item) => item.checkpoint.id === id) ||
    state.memories.find((item) => item.checkpoint.id === id);
  if (memory) {
    selectMemory(memory.id, { reveal: true });
    return;
  }
  state.selectedCheckpoint = id;
  state.selectedMemory = null;
  state.selectedNode = id;
  renderSessions();
  renderMemories();
  renderNote();
  renderMiniGraph();
  applyPathSelection();
}

function selectSession(id) {
  const memory = visibleMemories().find((item) => item.session.id === id) ||
    state.memories.find((item) => item.session.id === id);
  if (memory) selectMemory(memory.id, { reveal: true });
}

function applyPathSelection() {
  for (const card of $$('.path-card', els.answer)) {
    card.classList.toggle('selected', card.dataset.memory === state.selectedMemory);
  }
}

function revealFocusedMemory() {
  requestAnimationFrame(() => {
    const row = els.memoryList.querySelector(`.memory[data-id="${cssEscape(state.selectedMemory || '')}"]`);
    if (!row) return;
    const listRect = els.memoryList.getBoundingClientRect();
    const rowRect = row.getBoundingClientRect();
    if (rowRect.top < listRect.top || rowRect.bottom > listRect.bottom) {
      row.scrollIntoView({ block: 'nearest' });
    }
  });
}

function focusMemory() {
  const id = state.selectedMemory || state.answer?.used?.[0]?.id;
  if (id) {
    const memory = state.memories.find((item) => item.id === id);
    if (memory) return memory;
  }
  return visibleMemories()[0] || state.memories[0] || null;
}

/* ---------- focus and modal helpers ---------- */

const FOCUSABLE =
  'a[href], button:not([disabled]), input, select, textarea, [tabindex]:not([tabindex="-1"])';

function focusedKey(container) {
  const active = document.activeElement;
  if (!active || !container.contains(active)) return null;
  return active.dataset.focusKey || null;
}

function restoreFocus(container, key) {
  if (!key) return;
  const next = container.querySelector(`[data-focus-key="${cssEscape(key)}"]`);
  if (next) next.focus({ preventScroll: true });
}

function trapFocus(event, container) {
  const items = $$(FOCUSABLE, container).filter(
    (node) => node.getClientRects().length > 0 && !node.hidden
  );
  if (!items.length) return;
  const first = items[0];
  const last = items[items.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}

function setBackgroundInert(inert) {
  for (const node of [
    $('.topbar'),
    $('.workspace'),
    els.banner,
  ]) {
    if (node) node.inert = inert;
  }
}

/* ---------- selected-path map ---------- */

function renderMiniGraph() {
  els.graph.replaceChildren();
  const memory = focusMemory();

  if (!memory) {
    els.graphEmpty.hidden = false;
    els.graphEmpty.textContent = 'No memory selected. Ask a question or switch a memory on.';
    els.graphHint.textContent = 'no memory selected';
    renderLegend(els.legend, legendItems({ skills: false }));
    return;
  }

  els.graphEmpty.hidden = true;
  els.graphHint.textContent = `${memory.id} · ${memory.kind} · ${memory.active ? 'on' : 'off'}`;

  const width = 900;
  const height = 260;
  els.graph.setAttribute('viewBox', `0 0 ${width} ${height}`);
  els.graph.setAttribute('aria-label', `Path for ${memory.id}: checkpoint ${memory.checkpoint.id}, session ${memory.session.id}, agent ${memory.agent.id}`);

  const nodes = [];
  const edges = [];
  const point = (id, x, y, extra = {}) => ({ id, x, y, ...extra });

  const sessionPoint = point(memory.session.id, 90, 138);
  const checkpointPoint = point(memory.checkpoint.id, 292, 138);
  const memoryPoint = point(memory.id, 500, 138);
  const agentPoint = point(memory.agent.id, 730, 138);
  const positions = new Map([
    [sessionPoint.id, sessionPoint],
    [checkpointPoint.id, checkpointPoint],
    [memoryPoint.id, memoryPoint],
    [agentPoint.id, agentPoint],
  ]);

  const memoryNode = {
    id: memory.id,
    label: 'Memory',
    kind: memory.kind,
    text: memory.text,
    active: memory.active,
  };
  const sessionNode = {
    id: memory.session.id,
    label: 'Session',
    kind: 'session',
    text: memory.session.title,
  };
  const checkpointNode = {
    id: memory.checkpoint.id,
    label: 'Checkpoint',
    kind: 'checkpoint',
    text: memory.checkpoint.summary,
  };
  const agentNode = {
    id: memory.agent.id,
    label: 'Agent',
    kind: 'agent',
    text: memory.agent.name,
  };
  nodes.push(sessionNode, checkpointNode, memoryNode, agentNode);

  edges.push(
    { source: memory.session.id, target: memory.checkpoint.id, type: 'HAS' },
    { source: memory.id, target: memory.checkpoint.id, type: 'FROM' },
    { source: memory.session.id, target: memory.agent.id, type: 'RUN_BY' },
    { source: memory.id, target: memory.agent.id, type: 'SCOPED_TO' }
  );

  const commitNodes = memory.informed_commits.map((commit, index, all) => {
    const x = 500 + (index - (all.length - 1) / 2) * 104;
    positions.set(commit.sha, point(commit.sha, x, 42));
    edges.push({ source: memory.id, target: commit.sha, type: 'INFORMED' });
    return { id: commit.sha, label: 'Commit', kind: 'commit', text: commit.message };
  });
  nodes.push(...commitNodes);

  const edgeLayer = svgEl('g', { class: 'edges' });
  for (const edge of edges) {
    const source = positions.get(edge.source);
    const target = positions.get(edge.target);
    if (!source || !target) continue;
    edgeLayer.append(svgEl('path', {
      class: `edge${edge.type === 'INFORMED' ? ' informed' : ''}`,
      d: edgePath(source, target),
      pathLength: 1,
    }));
  }

  const nodeLayer = svgEl('g', { class: 'nodes' });
  for (const node of nodes) {
    const at = positions.get(node.id);
    if (!at) continue;
    nodeLayer.append(
      miniNode(node, at, {
        selected: node.id === state.selectedMemory || node.id === state.selectedCheckpoint,
        onSelect: () => {
          if (node.label === 'Memory') selectMemory(node.id, { reveal: true });
          else if (node.label === 'Checkpoint') selectCheckpoint(node.id);
          else if (node.label === 'Session') selectSession(node.id);
        },
        onHover: () => {
          els.graphHint.textContent = `${node.label} · ${truncate(node.text || node.id, 58)}`;
        },
        onLeave: () => {
          els.graphHint.textContent = `${memory.id} · ${memory.kind} · ${memory.active ? 'on' : 'off'}`;
        },
      })
    );
  }

  els.graph.append(edgeLayer, nodeLayer);
  renderLegend(els.legend, legendItems({ skills: false }));
}

function miniNode(node, at, options) {
  const radius =
    nodeShapeRadius(node) + (node.label === 'Memory' && node.active !== false ? 2 : 0);
  const group = svgEl('g', {
    class: `node kind-${node.kind}${node.label === 'Memory' ? ' memory' : ''}${node.label === 'Memory' && !node.active ? ' inactive' : ''}${options.selected ? ' selected' : ''}`,
    transform: `translate(${at.x}, ${at.y})`,
    tabindex: '0',
    role: 'button',
  });

  group.append(makeShape(node, radius));
  const label = svgEl('text', {
    class: 'label',
    y: radius + 14,
  });
  label.textContent = truncate(node.label === 'Commit' ? node.id.slice(0, 7) : node.id, 18);
  group.append(label);

  const title = svgEl('title');
  title.textContent = `${node.label} · ${node.id}\n${node.text || ''}`;
  group.append(title);

  group.addEventListener('click', (event) => {
    event.stopPropagation();
    options.onSelect();
  });
  group.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      options.onSelect();
    }
  });
  group.addEventListener('mouseenter', options.onHover);
  group.addEventListener('mouseleave', options.onLeave);
  group.addEventListener('focus', options.onHover);
  group.addEventListener('blur', options.onLeave);
  return group;
}

/* ---------- full graph ---------- */

function openFullGraph() {
  els.fullGraphModal.hidden = false;
  setBackgroundInert(true);
  const active = state.memories.filter((memory) => memory.active).length;
  els.fullGraphHint.textContent = `${state.memories.length} memories · ${active} active · ${state.sessions.length} sessions`;
  renderFullGraph();
  requestAnimationFrame(() => els.closeFullGraph.focus());
}

function closeFullGraph() {
  els.fullGraphModal.hidden = true;
  setBackgroundInert(false);
  els.fullGraphBtn.focus();
}

function renderFullGraph() {
  els.fullGraph.replaceChildren();
  const nodes = state.graph.nodes;
  if (!nodes.length) return;

  const width = 1200;
  const height = 720;
  els.fullGraph.setAttribute('viewBox', `0 0 ${width} ${height}`);

  const positions = layoutFullGraph(nodes, width, height);
  const edgeLayer = svgEl('g', { class: 'edges' });
  const nodeLayer = svgEl('g', { class: 'nodes' });
  const headerLayer = svgEl('g', { class: 'headers' });
  for (const column of Object.values(FULL_GRAPH_COLUMNS)) {
    const header = svgEl('text', {
      class: 'col-label',
      x: column.x * width,
      y: 18,
    });
    header.textContent = column.title;
    headerLayer.append(header);
  }
  const columnXs = Object.values(FULL_GRAPH_COLUMNS)
    .map((column) => column.x)
    .sort((a, b) => a - b);
  for (let index = 0; index < columnXs.length - 1; index += 1) {
    const dividerX = ((columnXs[index] + columnXs[index + 1]) / 2) * width;
    headerLayer.append(
      svgEl('line', {
        class: 'col-divider',
        x1: dividerX,
        y1: 30,
        x2: dividerX,
        y2: height - 16,
      })
    );
  }
  const adjacency = new Map(nodes.map((node) => [node.id, new Set()]));
  const edgeEls = [];

  for (const edge of state.graph.edges) {
    const source = positions.get(edge.source);
    const target = positions.get(edge.target);
    if (!source || !target) continue;
    const line = svgEl('path', {
      class: `edge${edge.type === 'INFORMED' ? ' informed' : ''}`,
      d: edgePath(source, target),
      pathLength: 1,
    });
    edgeLayer.append(line);
    edgeEls.push({ edge, line });
    adjacency.get(edge.source)?.add(edge.target);
    adjacency.get(edge.target)?.add(edge.source);
  }

  for (const node of nodes) {
    const at = positions.get(node.id);
    if (!at) continue;
    const group = fullNode(node, at, {
      selected: node.id === state.selectedNode,
      degree: adjacency.get(node.id)?.size || 0,
      onEnter: () => {
        inspectNode(node);
        highlightFullNode(node.id, adjacency, edgeEls);
      },
      onLeave: () => clearFullHighlight(edgeEls),
      onSelect: () => {
        inspectNode(node);
        if (node.label === 'Memory') {
          selectMemory(node.id, { reveal: true });
          closeFullGraph();
          return;
        }
        state.selectedNode = node.id;
        for (const other of $$('.node', els.fullGraph)) {
          other.classList.toggle('selected', other.dataset.id === node.id);
        }
      },
    });
    nodeLayer.append(group);
  }

  els.fullGraph.append(edgeLayer, nodeLayer, headerLayer);
  renderLegend(els.fullLegend, legendItems({ files: true }));
}

function layoutFullGraph(nodes, width, height) {
  const groups = new Map();
  for (const node of nodes) {
    if (!groups.has(node.label)) groups.set(node.label, []);
    groups.get(node.label).push(node);
  }

  const positions = new Map();
  for (const [label, group] of groups) {
    const column = FULL_GRAPH_COLUMNS[label] || { x: 0.5, top: 0.12, bottom: 0.88 };
    group.sort((a, b) => String(a.id).localeCompare(String(b.id)));
    group.forEach((node, index) => {
      const y = group.length === 1
        ? ((column.top + column.bottom) / 2) * height
        : (column.top + (index * (column.bottom - column.top)) / (group.length - 1)) * height;
      positions.set(node.id, { x: column.x * width, y });
    });
  }
  return positions;
}

function fullNode(node, at, options) {
  const baseRadius = nodeShapeRadius(node);
  const radius = Math.min(baseRadius + (options.degree || 0) * 0.8, baseRadius + 5);
  const group = svgEl('g', {
    class: `node kind-${node.kind}${node.label === 'Memory' ? ' memory' : ''}${node.label === 'Memory' && !node.active ? ' inactive' : ''}${options.selected ? ' selected' : ''}`,
    transform: `translate(${at.x}, ${at.y})`,
    tabindex: '0',
    role: 'button',
  });
  group.dataset.id = node.id;

  group.append(makeShape(node, radius));

  if (node.label === 'Memory') {
    const text = svgEl('text', { class: 'label side', x: radius + 9, y: 4 });
    text.textContent = truncate(node.text, 28);
    group.append(text);
  } else {
    const text = svgEl('text', { class: 'label', y: radius + 13 });
    if (node.label === 'Session') text.textContent = truncate(node.text || node.id, 22);
    else if (node.label === 'Agent') text.textContent = truncate(node.text || node.id, 18);
    else if (node.label === 'Skill') text.textContent = truncate(node.text || node.id, 18);
    else if (node.label === 'Checkpoint') text.textContent = node.id;
    else if (node.label === 'Commit') text.textContent = String(node.id).slice(0, 7);
    else if (node.label === 'File') text.textContent = truncate(String(node.id).split(/[\\/]/).pop(), 20);
    else text.textContent = truncate(node.text || node.id, 20);
    group.append(text);
  }

  const title = svgEl('title');
  title.textContent = `${node.label} · ${node.id}\n${node.text || ''}`;
  group.append(title);

  group.addEventListener('mouseenter', options.onEnter);
  group.addEventListener('mouseleave', options.onLeave);
  group.addEventListener('focus', options.onEnter);
  group.addEventListener('blur', options.onLeave);
  group.addEventListener('click', (event) => {
    event.stopPropagation();
    options.onSelect();
  });
  group.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      options.onSelect();
    }
  });
  return group;
}

function highlightFullNode(id, adjacency, edgeEls) {
  const neighbors = adjacency.get(id) || new Set();
  for (const group of $$('.node', els.fullGraph)) {
    const nodeId = group.dataset.id;
    group.classList.toggle('dim', nodeId !== id && !neighbors.has(nodeId));
  }
  for (const { edge, line } of edgeEls) {
    line.classList.toggle('hot', edge.source === id || edge.target === id);
    line.classList.toggle('dim', edge.source !== id && edge.target !== id);
  }
}

function clearFullHighlight(edgeEls) {
  for (const group of $$('.node', els.fullGraph)) group.classList.remove('dim');
  for (const { line } of edgeEls) line.classList.remove('hot', 'dim');
}

function inspectNode(node) {
  els.fullGraphDetail.replaceChildren();
  els.fullGraphDetail.append(el('strong', null, `${node.label} ${node.id}`));
  const suffix = node.label === 'Memory' && !node.active ? ' (off)' : '';
  els.fullGraphDetail.append(
    document.createTextNode(` — ${truncate(node.text || '', 150)}${suffix}`)
  );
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
  els.fullGraphModal.hidden = true;
  setBackgroundInert(true);
  els.compareQuestion.value = state.question;
  els.compareMemory.value = '';
  populateCompareMemories();
  els.compareModal.hidden = false;
  runCompare();
  requestAnimationFrame(() => els.compareQuestion.focus());
}

function closeCompare() {
  els.compareModal.hidden = true;
  setBackgroundInert(false);
  els.compareBtn.focus();
}

function populateCompareMemories() {
  const previous = els.compareMemory.value;
  els.compareMemory.replaceChildren();
  const memories = memoriesForAgent();
  for (const memory of memories) {
    const option = document.createElement('option');
    option.value = memory.id;
    option.textContent = `${memory.kind} · ${truncate(memory.text, 64)}`;
    els.compareMemory.append(option);
  }
  const ids = new Set(memories.map((memory) => memory.id));
  const answerId = state.answer?.used?.[0]?.id;
  const fallback = memories.find((memory) => memory.kind === 'decision')?.id || memories[0]?.id || '';
  const preferred = ids.has(previous)
    ? previous
    : (answerId && ids.has(answerId) ? answerId : fallback);
  els.compareMemory.value = preferred;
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
  const meta = el('div', 'answer-meta');
  meta.append(el(
    'span',
    `used-count${data.used_count === 0 ? ' zero' : ''}${data.conflict ? ' conflict' : ''}`,
    data.used_count === 0 ? 'No memory used' : `Used ${data.used_count}`
  ));
  if (data.conflict) meta.append(el('span', 'conflict-chip', 'Conflict'));
  body.append(meta);

  body.append(el('p', 'answer-text', data.answer));

  if (data.used.length) {
    const paths = el('ul', 'paths');
    for (const memory of data.used) {
      const item = el('li', 'path');
      item.append(el('span', 'path-text', memory.path));
      item.append(el('span', 'path-note', memory.checkpoint.summary));
      paths.append(item);
    }
    body.append(paths);
  }

  column.append(body);
  column.classList.toggle('diff', data.answer !== all.full.answer);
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
    if (state.query) {
      const haystack = [
        memory.text,
        memory.id,
        memory.kind,
        memory.checkpoint.id,
        memory.checkpoint.summary,
        memory.session.id,
        memory.session.title,
        memory.agent.id,
        ...memory.skills,
      ]
        .join(' ')
        .toLowerCase();
      if (!haystack.includes(state.query)) return false;
    }
    return true;
  });
}

function agentScope(agentId) {
  const ids = new Set([agentId]);
  const byId = new Map(state.agents.map((agent) => [agent.id, agent]));
  let current = byId.get(agentId)?.parent_id;
  while (current && !ids.has(current)) {
    ids.add(current);
    current = byId.get(current)?.parent_id;
  }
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

/* ---------- SVG helpers ---------- */

function svgEl(tag, attributes = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  return node;
}

function edgePath(source, target) {
  const dx = target.x - source.x;
  const bend = Math.max(24, Math.abs(dx) * 0.45) * (dx >= 0 ? 1 : -1);
  return (
    `M ${source.x} ${source.y} ` +
    `C ${source.x + bend} ${source.y}, ${target.x - bend} ${target.y}, ${target.x} ${target.y}`
  );
}

function makeShape(node, radius = nodeShapeRadius(node)) {
  const wrap = svgEl('g', { class: 'shape-wrap' });
  wrap.append(svgEl('circle', { class: 'halo', r: Math.max(6, radius * 1.85) }));
  if (node.label === 'Commit' || node.label === 'File') {
    const size = radius * 2;
    wrap.append(
      svgEl('rect', {
        class: 'shape',
        x: -size / 2,
        y: -size / 2,
        width: size,
        height: size,
        rx: 1.5,
      })
    );
    return wrap;
  }
  if (node.label === 'Skill') {
    wrap.append(
      svgEl('polygon', {
        class: 'shape',
        points: `0,${-radius} ${radius},0 0,${radius} ${-radius},0`,
      })
    );
    return wrap;
  }
  wrap.append(svgEl('circle', { class: 'shape', r: radius }));
  return wrap;
}

function nodeShapeRadius(node) {
  if (node.label === 'Memory') return node.active === false ? 6 : 8;
  if (node.label === 'Session') return 9;
  if (node.label === 'Agent') return 7;
  if (node.label === 'Checkpoint') return 4;
  if (node.label === 'Commit') return 5;
  if (node.label === 'Skill') return 5;
  return 4;
}

function renderLegend(target, items) {
  target.replaceChildren();
  for (const [label, color, shape] of items) {
    const span = el('span');
    const dot = document.createElement('i');
    dot.style.background = color;
    if (shape) dot.className = shape;
    span.append(dot, document.createTextNode(label));
    target.append(span);
  }
}

function legendItems(options = {}) {
  const items = [
    ['memory', 'var(--on)', ''],
    ['checkpoint', 'var(--faint)', ''],
    ['session', 'var(--link)', ''],
    ['agent', 'var(--ink)', ''],
    ['commit', 'var(--amber)', 'square'],
  ];
  if (options.skills !== false) items.push(['skill', 'var(--violet)', 'diamond']);
  if (options.files) items.push(['file', 'var(--faint)', 'square']);
  return items;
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

function formatBytes(bytes) {
  if (!Number.isFinite(bytes)) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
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
