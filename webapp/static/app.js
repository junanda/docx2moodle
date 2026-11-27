'use strict';

// ---- small helpers ----------------------------------------------------------

const TYPE_LABELS = {
  multichoice: 'Multiple choice',
  truefalse: 'True / false',
  shortanswer: 'Short answer',
  numerical: 'Numeric',
  essay: 'Essay',
  matching: 'Matching',
  cloze: 'Cloze (fill in the blanks)',
  gapselect: 'Select missing words (drop-downs)',
  ddwtos: 'Drag and drop into text',
  ordering: 'Ordering',
  description: 'Text only (no answer)',
};
const GAP_TYPES = ['gapselect', 'ddwtos'];
const NUMBERING_LABELS = { abc: 'a. b. c.', ABCD: 'A. B. C.', 123: '1. 2. 3.', none: 'No numbering' };
const PLUGIN = '@@PLUGINFILE@@/';

function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'html') el.innerHTML = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'value') el.value = v;
    else if (k === 'checked') el.checked = !!v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

// replaceChildren, skipping the null / false left by conditional parts.
function put(el, ...children) {
  el.replaceChildren(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
}

function esc(s) {
  return String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

function stripTags(html) {
  const d = document.createElement('div');
  d.innerHTML = html || '';
  return (d.textContent || '').replace(/\s+/g, ' ').trim();
}

async function api(method, url, body, headers = {}) {
  const opts = { method, headers: { ...headers } };
  if (body instanceof Blob) opts.body = body;
  else if (body !== undefined) {
    opts.body = JSON.stringify(body);
    opts.headers['Content-Type'] = 'application/json';
  }
  const res = await fetch(url, opts);
  const isJson = (res.headers.get('content-type') || '').includes('json');
  const data = isJson ? await res.json() : null;
  if (!res.ok) {
    const err = new Error((data && data.error) || `${res.status} ${res.statusText}`);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

// Parser warnings the person can dismiss, plus image notes the server works out on
// every save (they go away once the picture is replaced).
function hasNotes(q) {
  return q.warnings.length > 0 || (q.image_notes || []).length > 0;
}

const IMAGE_TYPES = 'image/png,image/jpeg,image/gif,image/webp';

function toast(message, kind = 'info', ms = 3500) {
  const el = h('div', { class: `toast toast-${kind}` }, message);
  document.getElementById('toasts').append(el);
  setTimeout(() => el.remove(), ms);
}

function when(ts) {
  const d = new Date(ts * 1000);
  const mins = Math.round((Date.now() - d.getTime()) / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins} min ago`;
  if (mins < 60 * 24) return `${Math.round(mins / 60)} h ago`;
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
}

function plural(n, word) {
  return `${n} ${word}${n === 1 ? '' : 's'}`;
}

function typeset(el) {
  if (window.MathJax && MathJax.typesetPromise) {
    MathJax.typesetClear && MathJax.typesetClear([el]);
    MathJax.typesetPromise([el]).catch(() => {});
  }
}

// Two-step destructive buttons: first click arms, second click acts.
function confirmButton(label, confirmLabel, onConfirm, cls = 'btn btn-sm btn-danger') {
  let armed = null;
  const btn = h('button', {
    type: 'button',
    class: cls,
    onclick: async (e) => {
      e.stopPropagation();
      if (!armed) {
        btn.textContent = confirmLabel;
        btn.classList.add('confirming');
        armed = setTimeout(() => {
          armed = null;
          btn.textContent = label;
          btn.classList.remove('confirming');
        }, 3000);
        return;
      }
      clearTimeout(armed);
      armed = null;
      btn.disabled = true;
      try { await onConfirm(); } finally { btn.disabled = false; }
    },
  }, label);
  return btn;
}

const ICON_UPLOAD = '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 16V4"/><path d="m6 10 6-6 6 6"/><path d="M4 20h16"/></svg>';

// Line icons (Lucide shapes), drawn in the current text colour.
const ICON_PATHS = {
  check: '<path d="M20 6 9 17l-5-5"/>',
  x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  up: '<path d="m5 12 7-7 7 7"/><path d="M12 19V5"/>',
  left: '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>',
  right: '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
  plus: '<path d="M5 12h14"/><path d="M12 5v14"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
  copy: '<rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
  file: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M16 13H8"/><path d="M16 17H8"/><path d="M10 9H8"/>',
  image: '<rect width="18" height="18" x="3" y="3" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.1-3.1a2 2 0 0 0-2.8 0L6 21"/>',
  code: '<path d="m16 18 6-6-6-6"/><path d="m8 6-6 6 6 6"/>',
  eraser: '<path d="m7 21-4.3-4.3c-1-1-1-2.5 0-3.4l9.6-9.6c1-1 2.5-1 3.4 0l5.6 5.6c1 1 1 2.5 0 3.4L13 21"/><path d="M22 21H7"/><path d="m5 11 9 9"/>',
  alert: '<circle cx="12" cy="12" r="10"/><path d="M12 8v4"/><path d="M12 16h.01"/>',
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
};

function svg(name) {
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON_PATHS[name]}</svg>`;
}

function icon(name) {
  return h('span', { class: 'icon', 'aria-hidden': 'true', html: svg(name) });
}

// ---- routing ----------------------------------------------------------------

const app = document.getElementById('app');
let pollTimer = null;
let review = null; // state of the open review screen

function setView(...nodes) {
  app.replaceChildren(...nodes);
  window.scrollTo(0, 0);
}

async function route() {
  clearTimeout(pollTimer);
  if (review) {
    await review.flush();
    if (review.headObserver) review.headObserver.disconnect();
  }
  review = null;
  const m = location.hash.match(/^#\/job\/(\w+)(?:\/(\w+))?/);
  if (m) showJob(m[1], m[2]);
  else showHome();
}
window.addEventListener('hashchange', route);
window.addEventListener('beforeunload', (e) => {
  if (review && review.dirty()) { e.preventDefault(); e.returnValue = ''; }
});
document.addEventListener('DOMContentLoaded', route);

// ---- home: upload + conversions list ----------------------------------------

function showHome() {
  document.title = 'docx2moodle';
  const jobsBody = h('div', { class: 'card' }, h('div', { class: 'empty' }, h('span', { class: 'spinner' })));
  setView(
    h('section', { class: 'hero' },
      h('div', {},
        h('h1', {}, 'Turn a Word quiz into Moodle questions'),
        h('p', {}, 'Upload the test you already have. Check the questions we found, fix anything that needs it, then download a Moodle XML file for your question bank.')),
      h('ol', { class: 'steps', 'aria-label': 'How it works' },
        h('li', {}, 'Upload .docx'), h('li', {}, 'Review & fix'), h('li', {}, 'Download XML'))),
    uploadCard(),
    h('div', { class: 'section-head' }, h('h2', {}, 'Your conversions')),
    jobsBody,
  );
  loadJobs(jobsBody);
}

function uploadCard() {
  const input = h('input', { type: 'file', accept: '.docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document', class: 'sr', id: 'file' });
  const category = h('input', { class: 'input', id: 'category', placeholder: 'e.g. Biology/Week 3', maxlength: '255' });
  const status = h('p', {}, 'or ', h('label', { for: 'file', class: 'pick' }, 'choose a .docx file'), ' · up to 25 MB');
  const drop = h('section', { class: 'drop', 'aria-label': 'Upload a Word file' },
    h('div', { class: 'drop-icon', html: ICON_UPLOAD }),
    h('h2', {}, 'Drop your Word quiz here'),
    status,
    input,
    h('div', { class: 'drop-options' },
      h('label', { class: 'field' }, h('span', {}, 'Question bank category (optional)'), category)),
    h('p', { class: 'drop-hint' },
      'Number the questions, letter the options, and mark the right answer with *, bold, highlight or an "Ans:" line. ',
      h('a', { href: 'guide.html' }, 'See every format that works'), ' or ',
      h('a', { href: '/sample-quiz.docx' }, 'download a sample file'), '.'));

  async function upload(file) {
    if (!file) return;
    if (!/\.docx$/i.test(file.name)) {
      toast('Only .docx files work. In Word, use File → Save As → Word Document (.docx).', 'error', 6000);
      return;
    }
    if (file.size > 25 * 1024 * 1024) {
      toast('That file is larger than 25 MB.', 'error');
      return;
    }
    drop.classList.add('busy');
    status.replaceChildren(h('span', { class: 'spinner' }), ` Uploading ${file.name}…`);
    try {
      const job = await api('POST', '/api/jobs', file, {
        'X-Filename': encodeURIComponent(file.name),
        'X-Category': encodeURIComponent(category.value.trim()),
      });
      location.hash = `#/job/${job.id}`;
    } catch (err) {
      toast(err.message, 'error', 6000);
      drop.classList.remove('busy');
      status.replaceChildren('or ', h('label', { for: 'file', class: 'pick' }, 'choose a .docx file'), ' · up to 25 MB');
    }
  }

  input.addEventListener('change', () => upload(input.files[0]));
  for (const ev of ['dragenter', 'dragover']) {
    drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add('over'); });
  }
  for (const ev of ['dragleave', 'drop']) {
    drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove('over'); });
  }
  drop.addEventListener('drop', (e) => upload(e.dataTransfer.files[0]));
  return drop;
}

async function loadJobs(container) {
  let jobs;
  try {
    ({ jobs } = await api('GET', '/api/jobs'));
  } catch (err) {
    container.replaceChildren(h('div', { class: 'empty' }, h('strong', {}, 'Could not load your conversions'), err.message));
    return;
  }
  if (!jobs.length) {
    container.replaceChildren(h('div', { class: 'empty' },
      h('strong', {}, 'No conversions yet'),
      'Upload a Word quiz above, or try it with ', h('a', { href: '/sample-quiz.docx' }, 'the sample file'), '.'));
    return;
  }
  const rows = jobs.map((job) => {
    const link = `#/job/${job.id}`;
    const row = h('tr', {},
      h('td', {}, h('div', { class: 'file-cell' },
        h('span', { class: 'file-icon', 'aria-hidden': 'true', html: svg('file') }),
        h('a', { class: 'file', href: link }, job.filename))),
      h('td', { class: 'num' }, job.status === 'done' ? String(job.question_count) : '—'),
      h('td', {}, jobBadge(job)),
      h('td', { class: 'col-created muted' }, when(job.created_at)),
      h('td', {}, h('div', { class: 'actions' },
        job.status === 'done' && h('a', { class: 'btn btn-sm', href: link }, 'Review'),
        job.status === 'done' && h('button', {
          type: 'button', class: 'btn btn-sm', 'aria-label': `Download XML for ${job.filename}`,
          onclick: () => downloadXml(job.id, () => { location.hash = link; }),
        }, icon('download'), 'XML'),
        confirmButton('Delete', 'Delete?', async () => {
          await api('DELETE', `/api/jobs/${job.id}`);
          row.remove();
          if (!container.querySelector('tbody tr')) loadJobs(container);
        }))));
    return row;
  });
  container.replaceChildren(h('div', { class: 'table-wrap' }, h('table', { class: 'jobs' },
    h('thead', {}, h('tr', {},
      h('th', {}, 'File'), h('th', {}, 'Questions'), h('th', {}, 'Status'),
      h('th', { class: 'col-created' }, 'Uploaded'), h('th', {}, h('span', { class: 'sr' }, 'Actions')))),
    h('tbody', {}, rows))));
  if (jobs.some((j) => j.status === 'processing')) {
    pollTimer = setTimeout(() => loadJobs(container), 1500);
  }
}

function jobBadge(job) {
  if (job.status === 'processing') return h('span', { class: 'badge badge-busy' }, h('span', { class: 'spinner' }), 'Converting');
  if (job.status === 'failed') return h('span', { class: 'badge badge-danger' }, 'Failed');
  if (job.problem_count) return h('span', { class: 'badge badge-danger' }, `${job.problem_count} to fix`);
  if (job.note_count) return h('span', { class: 'badge badge-warn' }, `${job.note_count} to check`);
  return h('span', { class: 'badge badge-ok' }, 'Ready');
}

async function downloadXml(jobId, onProblems) {
  let res;
  try {
    res = window.isDesktop ? await saveToDownloads(`/api/jobs/${jobId}/save`) : await fetch(`/api/jobs/${jobId}/export.xml`);
  } catch {
    toast('Could not reach the server.', 'error');
    return false;
  }
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    if (res.status === 422 && data.problems && data.problems.length && onProblems) onProblems(data);
    else toast(data.error || 'Download failed.', 'error', 6000);
    return false;
  }
  if (window.isDesktop) {
    const saved = await res.json();
    toast(`Saved ${saved.name} to your Downloads folder. In Moodle: Question bank → Import → Moodle XML format.`, 'info', 7000);
    return true;
  }
  const blob = await res.blob();
  const cd = res.headers.get('content-disposition') || '';
  const m = cd.match(/filename\*=UTF-8''([^;]+)/);
  const name = m ? decodeURIComponent(m[1]) : 'questions.xml';
  const url = URL.createObjectURL(blob);
  const a = h('a', { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast(`Downloaded ${name}. In Moodle: Question bank → Import → Moodle XML format.`, 'info', 6000);
  return true;
}

// ---- job: processing, failed, review ----------------------------------------

async function showJob(id, questionId) {
  let job;
  try {
    job = await api('GET', `/api/jobs/${id}`);
  } catch (err) {
    setView(statusScreen('This conversion was not found', err.status === 404
      ? 'It may have been deleted.' : err.message, [h('a', { class: 'btn btn-primary', href: '#/' }, 'Back to conversions')]));
    return;
  }
  document.title = `${job.filename} · docx2moodle`;
  if (job.status === 'processing') {
    setView(statusScreen(`Reading ${job.filename}`, 'Finding the questions, options and answers. This usually takes a few seconds.',
      [], h('span', { class: 'spinner spinner-lg' })));
    pollTimer = setTimeout(() => { if (location.hash.startsWith(`#/job/${id}`)) showJob(id, questionId); }, 800);
    return;
  }
  if (job.status === 'failed') {
    setView(statusScreen(`We couldn't convert ${job.filename}`, null, [
      h('a', { class: 'btn btn-primary', href: '#/' }, 'Upload another file'),
      h('a', { class: 'btn', href: 'guide.html' }, 'Formatting guide'),
    ], null, job.error));
    return;
  }
  review = new Review(job, questionId);
}

function statusScreen(title, text, actions, icon, error) {
  return h('section', { class: 'card status-screen' },
    icon,
    h('h1', {}, title),
    text && h('p', {}, text),
    error && h('p', { class: 'error-text' }, error),
    h('div', { class: 'status-actions' }, actions));
}

class Review {
  constructor(job, questionId) {
    this.job = job;
    this.questions = job.quiz.questions;
    this.filter = 'all';
    this.timers = new Map();
    this.pending = new Map();
    this.inflight = new Set();
    this.selectedId = (this.questions.find((q) => q.id === questionId) || this.firstNeedingWork() || this.questions[0] || {}).id;
    this.render();
  }

  firstNeedingWork() {
    return this.questions.find((q) => q.include && q.problems.length);
  }

  get selected() {
    return this.questions.find((q) => q.id === this.selectedId);
  }

  imgUrl(html) {
    return (html || '').split(PLUGIN).join(`/api/jobs/${this.job.id}/images/`);
  }

  storeUrl(html) {
    return (html || '').split(`/api/jobs/${this.job.id}/images/`).join(PLUGIN);
  }

  // -- layout

  render() {
    this.metaEl = h('div', { class: 'review-meta' });
    this.bannerEl = h('div');
    this.listEl = h('div', { class: 'qlist-items', role: 'list' });
    this.editorEl = h('section', { class: 'card editor', 'aria-label': 'Question editor' });
    const seg = h('div', { class: 'seg', role: 'group', 'aria-label': 'Filter questions' },
      ...[['all', 'All'], ['attention', 'Needs attention']].map(([key, label]) => h('button', {
        type: 'button', 'aria-pressed': String(this.filter === key),
        onclick: (e) => {
          this.filter = key;
          seg.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b === e.currentTarget)));
          this.renderList();
        },
      }, label)));
    const head = h('div', { class: 'review-head' },
      h('div', {},
        h('a', { class: 'back', href: '#/' }, icon('left'), 'All conversions'),
        h('h1', {}, this.job.filename),
        this.metaEl),
      h('div', { class: 'review-actions' },
        h('button', { type: 'button', class: 'btn btn-primary', onclick: () => this.download() }, icon('download'), 'Download Moodle XML')));
    // The question list sticks just below the sticky header, whatever its height.
    this.headObserver = new ResizeObserver(() => {
      const sticky = getComputedStyle(head).position === 'sticky';
      document.documentElement.style.setProperty('--review-head-h', sticky ? `${head.offsetHeight}px` : '0px');
    });
    this.headObserver.observe(head);
    setView(
      head,
      this.bannerEl,
      h('div', { class: 'review-body' },
        h('aside', { class: 'card qlist', 'aria-label': 'Questions' },
          h('div', { class: 'qlist-head' }, h('strong', { class: 'small' }, 'Questions'), seg),
          this.listEl),
        this.editorEl));
    this.renderMeta();
    this.renderList();
    this.renderEditor();
  }

  renderMeta() {
    const qs = this.questions;
    const included = qs.filter((q) => q.include);
    const problems = included.filter((q) => q.problems.length).length;
    const notes = qs.filter(hasNotes).length;
    const clean = included.length - problems;
    const pct = included.length ? Math.round((clean / included.length) * 100) : 0;
    put(this.metaEl,
      included.length > 0 && h('span', { class: 'progress', title: 'Questions in the export that Moodle will accept' },
        h('span', {
          class: 'progress-track', role: 'progressbar', 'aria-label': 'Ready to export',
          'aria-valuemin': '0', 'aria-valuemax': String(included.length), 'aria-valuenow': String(clean),
        }, h('span', { class: 'progress-fill', style: `width:${pct}%` })),
        `${clean}/${included.length} ready`),
      h('span', { class: 'badge' }, plural(qs.length, 'question')),
      included.length !== qs.length && h('span', { class: 'badge' }, `${included.length} in export`),
      problems ? h('span', { class: 'badge badge-danger' }, `${problems} to fix`) : h('span', { class: 'badge badge-ok' }, 'Ready to export'),
      notes ? h('span', { class: 'badge badge-warn' }, `${notes} to check`) : null);
  }

  renderList() {
    const items = this.questions
      .filter((q) => this.filter === 'all' || q.problems.length || hasNotes(q))
      .map((q) => this.listItem(q));
    this.listEl.replaceChildren(...(items.length ? items : [h('p', { class: 'muted small', style: 'padding:10px' }, 'Nothing needs attention.')]));
  }

  listItem(q) {
    const index = this.questions.indexOf(q);
    const dot = q.include && q.problems.length ? 'problem' : hasNotes(q) ? 'note' : 'none';
    return h('div', {
      class: `qitem${q.id === this.selectedId ? ' active' : ''}${q.include ? '' : ' excluded'}`,
      role: 'listitem', 'data-id': q.id,
    },
    h('input', {
      type: 'checkbox', checked: q.include, title: 'Include in the export', 'aria-label': `Include question ${index + 1} in the export`,
      onchange: (e) => this.update(q, { include: e.target.checked }),
    }),
    h('button', { type: 'button', class: 'qitem-main', onclick: () => this.select(q.id) },
      h('span', { class: 'qnum' }, `Q${index + 1}`),
      h('span', { class: 'qtitle' }, (q.title || '').replace(/^Q\d+\s+/, '') || stripTags(q.stem_html) || '(empty)'),
      h('span', { class: 'qtype' }, TYPE_LABELS[q.type] || q.type)),
    h('span', { class: `dot dot-${dot}`, title: dot === 'problem' ? 'Needs fixing' : dot === 'note' ? 'Check this' : '' }));
  }

  refreshListItem(q) {
    const old = this.listEl.querySelector(`[data-id="${q.id}"]`);
    if (old) old.replaceWith(this.listItem(q));
  }

  select(id) {
    this.selectedId = id;
    history.replaceState(null, '', `#/job/${this.job.id}/${id}`);
    this.listEl.querySelectorAll('.qitem').forEach((el) => el.classList.toggle('active', el.dataset.id === id));
    this.renderEditor();
  }

  // -- saving

  update(q, changes, { rerender = false } = {}) {
    Object.assign(q, changes);
    this.pending.set(q.id, q);
    clearTimeout(this.timers.get(q.id));
    this.timers.set(q.id, setTimeout(() => this.save(q), 500));
    this.setSaveState('Unsaved');
    if ('include' in changes) {
      this.refreshListItem(q);
      this.renderMeta();
    }
    if (q.id === this.selectedId) {
      if (rerender) this.renderEditor();
      else this.renderPreview();
    }
  }

  payload(q) {
    const keys = ['type', 'title', 'stem_html', 'points', 'single', 'shuffle', 'answer_numbering', 'choices', 'true_answer',
      'answers', 'case_sensitive', 'numeric', 'unit', 'distractors', 'items', 'pairs', 'grader_info', 'general_feedback', 'correct_feedback', 'incorrect_feedback',
      'category', 'tags', 'warnings', 'include'];
    return Object.fromEntries(keys.map((k) => [k, q[k]]));
  }

  async save(q) {
    clearTimeout(this.timers.get(q.id));
    this.timers.delete(q.id);
    if (!this.pending.has(q.id)) return;
    this.pending.delete(q.id);
    this.inflight.add(q.id);
    this.setSaveState('Saving…');
    try {
      const saved = await api('PUT', `/api/jobs/${this.job.id}/questions/${q.id}`, this.payload(q));
      // Keep what the person typed since this request left; take the server's checks and cleanups.
      q.problems = saved.problems;
      q.image_notes = saved.image_notes;
      q.stem_text = saved.stem_text;
      if (!q.title) q.title = saved.title;
      // The server turns [[...]] blanks into cloze codes; the editor keeps showing brackets.
      if (q.type === 'cloze' && !this.pending.has(q.id)) {
        q.stem_html = saved.stem_html;
        if (q.id === this.selectedId) this.renderPreview();
      }
      this.refreshListItem(q);
      this.renderMeta();
      if (q.id === this.selectedId) this.renderMessages();
      this.clearBannerFor(q);
      this.setSaveState(this.pending.size ? 'Unsaved' : 'Saved');
    } catch (err) {
      this.pending.set(q.id, q);
      this.setSaveState('Not saved', true);
      toast(`Could not save: ${err.message}`, 'error', 6000);
    } finally {
      this.inflight.delete(q.id);
    }
  }

  async flush() {
    await Promise.all([...this.pending.values()].map((q) => this.save(q)));
  }

  dirty() {
    return this.pending.size > 0 || this.inflight.size > 0;
  }

  setSaveState(text, error = false) {
    if (!this.saveEl) return;
    this.saveEl.textContent = text;
    this.saveEl.classList.toggle('error', error);
  }

  async download() {
    await this.flush();
    this.bannerEl.replaceChildren();
    await downloadXml(this.job.id, (data) => this.showExportProblems(data));
  }

  clearBannerFor(q) {
    if (q.problems.length && q.include) return;
    const li = this.bannerEl.querySelector(`li[data-id="${q.id}"]`);
    if (!li) return;
    li.remove();
    if (!this.bannerEl.querySelector('li')) this.bannerEl.replaceChildren();
  }

  showExportProblems(data) {
    const items = data.problems.map((p) => {
      const q = this.questions.find((x) => x.id === p.id);
      const index = this.questions.indexOf(q) + 1;
      return h('li', { 'data-id': p.id },
        h('strong', {}, `Q${index}`),
        h('span', {}, p.problems.join('; ')),
        h('button', { type: 'button', class: 'btn btn-sm', onclick: () => this.select(p.id) }, 'Fix'),
        h('button', {
          type: 'button', class: 'btn btn-sm btn-ghost',
          onclick: () => this.update(q, { include: false }),
        }, 'Leave out'));
    });
    this.bannerEl.replaceChildren(h('div', { class: 'banner banner-danger', role: 'alert' },
      h('h3', {}, data.error), h('ul', {}, items)));
    if (data.problems[0]) this.select(data.problems[0].id);
  }

  // -- editor

  renderEditor() {
    const q = this.selected;
    this.stemEditor = null;
    if (!q) {
      this.editorEl.replaceChildren(h('div', { class: 'empty' }, h('strong', {}, 'No questions left'), 'Every question was deleted.'));
      return;
    }
    const index = this.questions.indexOf(q);
    this.saveEl = h('span', { class: 'save-state', 'aria-live': 'polite' }, this.pending.has(q.id) ? 'Unsaved' : '');
    this.msgEl = h('div', { class: 'msgs' });
    this.previewEl = h('div', { class: 'preview-body' });

    const typeSelect = h('select', {
      class: 'select', onchange: (e) => this.update(q, changeType(q, e.target.value), { rerender: true }),
    }, Object.entries(TYPE_LABELS).map(([k, v]) => h('option', { value: k, selected: k === q.type }, v)));

    const stem = this.rte(q.type === 'cloze' ? codesToBrackets(q.stem_html) : q.stem_html,
      (html) => this.update(q, { stem_html: html }), { placeholder: 'Question text' });
    this.stemEditor = stem;

    put(this.editorEl,
      h('div', { class: 'editor-top' },
        h('h2', {}, `Question ${index + 1}`, q.number && q.number !== index + 1 ? h('span', { class: 'muted small' }, ` (numbered ${q.number} in the file)`) : null),
        h('div', { class: 'editor-top-actions' },
          this.saveEl,
          h('button', { type: 'button', class: 'btn btn-sm btn-ghost', onclick: () => this.duplicate(q) }, icon('copy'), 'Duplicate'),
          confirmButton('Delete', 'Delete?', () => this.remove(q), 'btn btn-sm btn-ghost btn-danger'))),
      this.msgEl,
      h('div', { class: `row ${q.type === 'cloze' ? 'row-2' : 'row-3'}` },
        h('label', { class: 'field' }, h('span', {}, 'Type'), typeSelect),
        q.type !== 'cloze' && h('label', { class: 'field' }, h('span', {}, 'Points'),
          h('input', {
            class: 'input', type: 'number', min: '0', step: 'any', value: q.points ?? '',
            oninput: (e) => this.update(q, { points: e.target.value === '' ? null : Number(e.target.value) }),
          })),
        h('label', { class: 'field' }, h('span', {}, 'Name in the question bank'),
          h('input', { class: 'input', value: q.title, maxlength: '255', oninput: (e) => this.update(q, { title: e.target.value }) }))),
      h('div', { class: 'block' }, h('div', { class: 'block-label' }, 'Question text'),
        q.type === 'cloze' && h('div', { class: 'help', html: 'Write each blank as <code>[[answer]]</code>. Several right answers: <code>[[colour, color]]</code>. A drop-down: <code>[[*right, wrong, wrong]]</code>. A number: <code>[[9.8 ± 0.1]]</code>. Blanks turn into Moodle cloze codes when saved.' }),
        GAP_TYPES.includes(q.type) && h('div', { class: 'help', html: `Write each gap as <code>[[answer]]</code>, for example <code>The capital of Japan is [[Tokyo]].</code> Every answer goes into one word bank that students ${q.type === 'ddwtos' ? 'drag into the gaps' : 'pick from in each drop-down'}; add extra wrong words below. <a href="question-types.html#${q.type}">How to write it in Word</a>` }),
        q.type === 'ordering' && h('div', { class: 'help', html: 'Students see the items shuffled and drag them into order. <a href="question-types.html#ordering">How to write it in Word</a>' }),
        stem),
      this.typeSection(q),
      this.moreSection(q),
      h('div', { class: 'preview' }, h('div', { class: 'preview-label' }, icon('eye'), 'Student view · right answers ticked'), this.previewEl));
    this.renderMessages();
    this.renderPreview();
  }

  renderMessages() {
    const q = this.selected;
    if (!q || !this.msgEl) return;
    this.msgEl.replaceChildren(
      ...q.problems.map((p) => h('div', { class: 'msg msg-problem' }, icon('alert'), h('span', { class: 'grow' }, `Moodle would reject this: ${p}.`))),
      ...(q.image_notes || []).map((n) => h('div', { class: 'msg msg-note' }, icon('info'), h('span', { class: 'grow' },
        `${n[0].toUpperCase()}${n.slice(1)}. To replace a picture, click it in the editor, then use the picture button.`))),
      ...q.warnings.map((w, i) => h('div', { class: 'msg msg-note' }, icon('info'), h('span', { class: 'grow' }, w),
        h('button', {
          type: 'button', class: 'btn btn-sm btn-ghost',
          onclick: () => {
            this.update(q, { warnings: q.warnings.filter((_, j) => j !== i) });
            this.renderMessages();
            this.refreshListItem(q);
            this.renderMeta();
          },
        }, 'Dismiss'))));
  }

  typeSection(q) {
    switch (q.type) {
      case 'multichoice': return this.choicesEditor(q);
      case 'truefalse': return h('div', { class: 'block' }, h('div', { class: 'block-label' }, 'Correct answer'),
        h('div', { class: 'tf' }, [true, false].map((v) => h('button', {
          type: 'button', class: 'btn', 'aria-pressed': String(q.true_answer === v),
          onclick: () => this.update(q, { true_answer: v }, { rerender: true }),
        }, v ? 'True' : 'False'))));
      case 'shortanswer': return h('div', {},
        this.listEditor(q, 'answers', 'Accepted answers', 'Another accepted answer',
          q.case_sensitive ? 'Students must type one of these, with the same capital letters.'
            : 'Students must type one of these. Capital letters are ignored.'),
        h('label', { class: 'check', style: 'margin:-8px 0 22px' }, h('input', {
          type: 'checkbox', checked: q.case_sensitive,
          onchange: (e) => this.update(q, { case_sensitive: e.target.checked }, { rerender: true }),
        }), 'Capital letters must match ("Paris" is not "paris")'));
      case 'gapselect':
      case 'ddwtos': return this.listEditor(q, 'distractors', 'Extra wrong words (optional)', 'A wrong word',
        'They join the word bank to make guessing harder.');
      case 'ordering': return this.listEditor(q, 'items', 'Items, in the right order', 'Next item',
        'Write them top to bottom in the correct order; Moodle shuffles them for each student.', { reorder: true, min: 2 });
      case 'numerical': return h('div', { class: 'block' }, h('div', { class: 'row row-2' },
        h('label', { class: 'field' }, h('span', {}, 'Answer'), h('input', {
          class: 'input', type: 'number', step: 'any', value: q.numeric ? q.numeric[0] ?? '' : '',
          oninput: (e) => this.update(q, { numeric: [e.target.value === '' ? null : Number(e.target.value), (q.numeric || [])[1] || 0] }),
        })),
        h('label', { class: 'field' }, h('span', {}, 'Accept within ±'), h('input', {
          class: 'input', type: 'number', min: '0', step: 'any', value: q.numeric ? q.numeric[1] ?? 0 : 0,
          oninput: (e) => this.update(q, { numeric: [(q.numeric || [])[0] ?? null, Number(e.target.value) || 0] }),
        }))),
        h('label', { class: 'field', style: 'max-width:calc(50% - 7px)' }, h('span', {}, 'Unit (optional, e.g. cm)'), h('input', {
          class: 'input', value: q.unit || '', maxlength: '30', placeholder: 'No unit',
          oninput: (e) => this.update(q, { unit: e.target.value.trim() }),
        })));
      case 'essay': return h('div', { class: 'block' }, h('div', { class: 'block-label' }, 'Model answer for the marker (students never see it)'),
        this.rte(q.grader_info, (html) => this.update(q, { grader_info: html }), { placeholder: 'Optional' }));
      case 'matching': return this.pairsEditor(q);
      default: return null;
    }
  }

  choicesEditor(q) {
    const label = (i) => (q.answer_numbering === 'ABCD' ? String.fromCharCode(65 + i)
      : q.answer_numbering === '123' ? String(i + 1) : String.fromCharCode(97 + i));
    const rows = q.choices.map((c, i) => h('div', { class: 'opt' },
      h('button', {
        type: 'button', class: `opt-mark${q.single ? '' : ' multi'}`, 'aria-pressed': String(!!c.correct),
        title: c.correct ? 'Correct answer' : 'Mark as correct', 'aria-label': `Option ${label(i)}: ${c.correct ? 'correct' : 'mark as correct'}`,
        onclick: () => {
          const choices = q.choices.map((x, j) => ({ ...x, correct: q.single ? j === i : (j === i ? !x.correct : x.correct) }));
          this.update(q, { choices }, { rerender: true });
        },
      }, c.correct ? icon('check') : label(i)),
      h('div', { class: 'opt-body' },
        this.rte(c.html, (html) => {
          const choices = q.choices.slice();
          choices[i] = { ...choices[i], html, text: stripTags(html) };
          this.update(q, { choices });
        }, { small: true, placeholder: `Option ${label(i)}` }),
        h('input', {
          class: 'input opt-fb', placeholder: 'Feedback when chosen (optional)', value: stripTags(c.feedback),
          oninput: (e) => {
            const choices = q.choices.slice();
            choices[i] = { ...choices[i], feedback: esc(e.target.value) };
            this.update(q, { choices });
          },
        })),
      h('div', { class: 'opt-tools' },
        h('button', {
          type: 'button', class: 'btn btn-icon btn-ghost', title: 'Move up', 'aria-label': 'Move option up', disabled: i === 0,
          onclick: () => { const ch = q.choices.slice(); [ch[i - 1], ch[i]] = [ch[i], ch[i - 1]]; this.update(q, { choices: ch }, { rerender: true }); },
        }, icon('up')),
        h('button', {
          type: 'button', class: 'btn btn-icon btn-ghost', title: 'Remove option', 'aria-label': 'Remove option',
          onclick: () => this.update(q, { choices: q.choices.filter((_, j) => j !== i) }, { rerender: true }),
        }, icon('x')))));
    return h('div', { class: 'block' },
      h('div', { class: 'block-label' }, h('span', {}, 'Options'), h('span', {}, 'Click the letter to mark the right answer')),
      h('div', { class: 'opts' }, rows),
      h('div', { class: 'opts-foot' },
        h('button', {
          type: 'button', class: 'btn btn-sm', disabled: q.choices.length >= 26,
          onclick: () => this.update(q, { choices: [...q.choices, { html: '', text: '', correct: false, feedback: '' }] }, { rerender: true }),
        }, icon('plus'), 'Add option'),
        h('label', { class: 'check' }, h('input', {
          type: 'checkbox', checked: !q.single,
          onchange: (e) => this.update(q, { single: !e.target.checked }, { rerender: true }),
        }), 'More than one right answer'),
        h('label', { class: 'check' }, h('input', {
          type: 'checkbox', checked: q.shuffle, onchange: (e) => this.update(q, { shuffle: e.target.checked }),
        }), 'Shuffle options'),
        h('label', { class: 'check' }, 'Numbering ', h('select', {
          class: 'select', style: 'width:auto;min-height:30px;padding:2px 6px',
          onchange: (e) => this.update(q, { answer_numbering: e.target.value }, { rerender: true }),
        }, Object.entries(NUMBERING_LABELS).map(([k, v]) => h('option', { value: k, selected: k === q.answer_numbering }, v))))));
  }

  listEditor(q, key, label, placeholder, help, { reorder = false, min = 1 } = {}) {
    const values = (q[key] || []).length ? q[key] : Array(min).fill('');
    const move = (i) => { const list = values.slice(); [list[i - 1], list[i]] = [list[i], list[i - 1]]; this.update(q, { [key]: list }, { rerender: true }); };
    return h('div', { class: 'block' },
      h('div', { class: 'block-label' }, label),
      help && h('p', { class: 'muted small', style: 'margin:0 0 8px' }, help),
      h('div', { class: 'list-inputs' }, values.map((v, i) => h('div', { class: 'list-input' },
        reorder && h('span', { class: 'match-label' }, `${i + 1}.`),
        h('input', {
          class: 'input', value: v, placeholder, 'aria-label': `${label}: ${i + 1}`,
          oninput: (e) => { const list = values.slice(); list[i] = e.target.value; this.update(q, { [key]: list }); },
        }),
        reorder && h('button', {
          type: 'button', class: 'btn btn-icon btn-ghost', title: 'Move up', 'aria-label': `Move item ${i + 1} up`,
          disabled: i === 0, onclick: () => move(i),
        }, icon('up')),
        values.length > 1 && h('button', {
          type: 'button', class: 'btn btn-icon btn-ghost', 'aria-label': `Remove ${i + 1}`,
          onclick: () => this.update(q, { [key]: values.filter((_, j) => j !== i) }, { rerender: true }),
        }, icon('x'))))),
      h('div', { class: 'opts-foot' }, h('button', {
        type: 'button', class: 'btn btn-sm', onclick: () => this.update(q, { [key]: [...values, ''] }, { rerender: true }),
      }, icon('plus'), 'Add')));
  }

  // Matching is edited as two lists, like the Word layout: the items, each choosing its
  // answer from a drop-down, and the answers a. b. c. It is stored as pairs: every item
  // with its answer, then every answer as a row without an item. Answers no item uses
  // are the extra wrong answers; the export leaves out the repeats.
  matchState(q) {
    this.matchCache = this.matchCache || new Map();
    let st = this.matchCache.get(q.id);
    if (!st || st.src !== q.pairs) {
      const isItem = (l) => !!(stripTags(l) || /<img/.test(l || ''));
      const items = [];
      const answers = [];
      const add = (a) => { if (a && !answers.includes(a)) answers.push(a); };
      for (const [l, r] of q.pairs) {
        const a = (r || '').trim();
        if (isItem(l) || !a) items.push([l || '', a]);
        else add(a);
      }
      items.forEach(([, a]) => add(a));
      st = { items, answers, src: q.pairs };
      this.matchCache.set(q.id, st);
    }
    return st;
  }

  saveMatch(q, st, opts) {
    const answers = st.answers.map((a) => a.trim()).filter(Boolean);
    const pairs = [...st.items.map(([l, r]) => [l, r.trim()]), ...answers.map((a) => ['', a])];
    st.src = pairs;
    this.update(q, { pairs }, opts);
  }

  pairsEditor(q) {
    const st = this.matchState(q);
    const letter = (i) => (i < 26 ? String.fromCharCode(97 + i) : String(i + 1));
    const selects = [];
    const fillSelect = (sel, item) => {
      put(sel, h('option', { value: '' }, '— choose the answer —'),
        st.answers.map((a, j) => a.trim() && h('option', { value: String(j) }, `${letter(j)}. ${a}`)));
      const at = item[1] ? st.answers.indexOf(item[1]) : -1;
      sel.value = at >= 0 ? String(at) : '';
    };
    const itemRows = st.items.map((item, i) => {
      const sel = h('select', {
        class: 'select', 'aria-label': `Answer for item ${i + 1}`,
        onchange: (e) => {
          item[1] = e.target.value === '' ? '' : st.answers[Number(e.target.value)];
          this.saveMatch(q, st);
        },
      });
      selects.push([sel, item]);
      fillSelect(sel, item);
      return h('div', { class: 'pair' },
        h('div', { class: 'match-item' }, h('span', { class: 'match-label' }, `${i + 1}.`),
          this.rte(item[0], (html) => { item[0] = html; this.saveMatch(q, st); }, { small: true, placeholder: 'Item' })),
        h('span', { class: 'pair-arrow', 'aria-hidden': 'true', html: svg('right') }),
        sel,
        h('button', {
          type: 'button', class: 'btn btn-icon btn-ghost', 'aria-label': `Remove item ${i + 1}`,
          onclick: () => { st.items.splice(i, 1); this.saveMatch(q, st, { rerender: true }); },
        }, icon('x')));
    });
    const answerRows = st.answers.map((a, i) => h('div', { class: 'match-answer' },
      h('span', { class: 'match-label' }, `${letter(i)}.`),
      h('input', {
        class: 'input', value: a, placeholder: 'Answer', 'aria-label': `Answer ${letter(i)}`,
        oninput: (e) => {
          const old = st.answers[i];
          st.answers[i] = e.target.value;
          st.items.forEach((it) => { if (it[1] === old) it[1] = e.target.value; });
          selects.forEach(([sel, it]) => fillSelect(sel, it));
          this.saveMatch(q, st);
        },
      }),
      h('button', {
        type: 'button', class: 'btn btn-icon btn-ghost', 'aria-label': `Remove answer ${letter(i)}`,
        onclick: () => {
          const old = st.answers[i];
          st.answers.splice(i, 1);
          st.items.forEach((it) => { if (it[1] === old) it[1] = ''; });
          this.saveMatch(q, st, { rerender: true });
        },
      }, icon('x'))));
    return h('div', {},
      h('div', { class: 'block' },
        h('div', { class: 'block-label' }, h('span', {}, 'Items'), h('span', {}, 'Choose the right answer for each item')),
        h('div', { class: 'opts' }, itemRows),
        h('div', { class: 'opts-foot' }, h('button', {
          type: 'button', class: 'btn btn-sm',
          onclick: () => { st.items.push(['', '']); this.saveMatch(q, st, { rerender: true }); },
        }, icon('plus'), 'Add item'))),
      h('div', { class: 'block' },
        h('div', { class: 'block-label' }, h('span', {}, 'Answers'), h('span', {}, 'Answers no item uses are extra wrong answers')),
        h('div', { class: 'opts' }, answerRows),
        h('div', { class: 'opts-foot' }, h('button', {
          type: 'button', class: 'btn btn-sm',
          onclick: () => { st.answers.push(''); this.saveMatch(q, st, { rerender: true }); },
        }, icon('plus'), 'Add answer'))));
  }

  moreSection(q) {
    const graded = ['multichoice', 'matching'].includes(q.type);
    const open = !!(q.general_feedback || q.correct_feedback || q.incorrect_feedback || q.tags.length);
    return h('details', { class: 'more', open },
      h('summary', {}, 'Feedback, category and tags'),
      h('div', { class: 'block' }, h('div', { class: 'block-label' }, 'General feedback (shown after answering)'),
        this.rte(q.general_feedback, (html) => this.update(q, { general_feedback: html }), { small: true, placeholder: 'Optional' })),
      graded && h('div', { class: 'row row-2' },
        h('div', {}, h('div', { class: 'block-label' }, 'When correct'),
          this.rte(q.correct_feedback, (html) => this.update(q, { correct_feedback: html }), { small: true, placeholder: 'Optional' })),
        h('div', {}, h('div', { class: 'block-label' }, 'When incorrect'),
          this.rte(q.incorrect_feedback, (html) => this.update(q, { incorrect_feedback: html }), { small: true, placeholder: 'Optional' }))),
      h('div', { class: 'row row-2' },
        h('label', { class: 'field' }, h('span', {}, 'Category (use / for sub-categories)'),
          h('input', { class: 'input', value: q.category || '', maxlength: '255', placeholder: 'Default category on import', oninput: (e) => this.update(q, { category: e.target.value }) })),
        h('label', { class: 'field' }, h('span', {}, 'Tags (comma separated)'),
          h('input', {
            class: 'input', value: q.tags.join(', '),
            oninput: (e) => this.update(q, { tags: e.target.value.split(',').map((t) => t.trim()).filter(Boolean) }),
          }))));
  }

  rte(stored, onChange, { small = false, placeholder = '' } = {}) {
    const area = h('div', {
      class: 'rte-area', contenteditable: 'true', role: 'textbox', 'aria-multiline': 'true',
      'aria-label': placeholder || 'Text', 'data-placeholder': placeholder,
    });
    // A picture the browser cannot draw (EMF, WMF) would be an invisible 0×0 box;
    // mark it so it shows as a dashed box that can be clicked and replaced.
    const watchImages = () => area.querySelectorAll('img').forEach((img) => {
      const broken = () => img.classList.add('img-broken');
      if (img.complete && !img.naturalWidth) broken();
      else img.addEventListener('error', broken, { once: true });
    });
    const fill = (html) => {
      area.innerHTML = this.imgUrl(html);
      watchImages();
    };
    fill(stored);
    const emit = () => {
      const copy = area.cloneNode(true);
      copy.querySelectorAll('img').forEach((img) => img.removeAttribute('class'));
      const html = copy.innerHTML;
      onChange(this.storeUrl(html.trim() === '<br>' ? '' : html));
    };

    // Pictures: click one to select it, then the picture button replaces it;
    // with none selected the button inserts at the cursor. Pasting or dropping
    // an image file uploads it the same way.
    let range = null;
    const selectedImg = () => area.querySelector('img.img-selected');
    const keepRange = () => {
      const sel = window.getSelection();
      if (sel.rangeCount && area.contains(sel.anchorNode)) range = sel.getRangeAt(0).cloneRange();
    };
    const placeImage = async (file) => {
      if (!file) return;
      const target = selectedImg();
      const at = range;
      let img;
      try {
        img = await this.uploadImage(file);
      } catch (err) {
        toast(err.message, 'error', 7000);
        return;
      }
      const el = h('img', { src: this.imgUrl(img.src), alt: '' });
      el.addEventListener('error', () => el.classList.add('img-broken'), { once: true });
      if (target && area.contains(target)) target.replaceWith(el);
      else if (at && area.contains(at.startContainer)) {
        at.collapse(false);
        at.insertNode(el);
      } else area.append(el);
      emit();
      toast(target ? 'Picture replaced' : 'Picture added');
    };
    const fileInput = h('input', {
      type: 'file', accept: IMAGE_TYPES, hidden: true,
      onchange: (e) => { placeImage(e.target.files[0]); e.target.value = ''; },
    });
    const pictureBtn = h('button', {
      type: 'button', class: 'rte-btn', title: 'Add or replace a picture', 'aria-label': 'Add or replace a picture',
      onmousedown: (e) => { e.preventDefault(); keepRange(); },
      onclick: () => fileInput.click(),
    }, icon('image'));
    area.addEventListener('click', (e) => {
      const old = selectedImg();
      if (old && old !== e.target) old.classList.remove('img-selected');
      if (e.target.tagName === 'IMG') e.target.classList.toggle('img-selected');
      pictureBtn.title = selectedImg() ? 'Replace the selected picture' : 'Add or replace a picture';
    });
    area.addEventListener('keyup', keepRange);
    area.addEventListener('mouseup', keepRange);
    area.addEventListener('blur', keepRange);
    const imageFile = (list) => [...(list || [])].find((f) => f.type.startsWith('image/'));
    const cmd = (label, command, title) => h('button', {
      type: 'button', class: 'rte-btn', title, 'aria-label': title,
      onmousedown: (e) => { e.preventDefault(); document.execCommand(command); emit(); },
    }, label);
    const wrapCode = h('button', {
      type: 'button', class: 'rte-btn', title: 'Code', 'aria-label': 'Code',
      onmousedown: (e) => {
        e.preventDefault();
        const sel = window.getSelection();
        if (!sel.rangeCount || sel.isCollapsed || !area.contains(sel.anchorNode)) return;
        const range = sel.getRangeAt(0);
        const code = document.createElement('code');
        code.append(range.extractContents());
        range.insertNode(code);
        emit();
      },
    }, icon('code'));
    area.addEventListener('input', emit);
    area.addEventListener('paste', (e) => {
      e.preventDefault();
      const file = imageFile(e.clipboardData.files);
      if (file) {
        keepRange();
        placeImage(file);
        return;
      }
      document.execCommand('insertText', false, e.clipboardData.getData('text/plain'));
    });
    area.addEventListener('drop', (e) => {
      e.preventDefault();
      const file = imageFile(e.dataTransfer.files);
      if (!file) return;
      const at = document.caretRangeFromPoint ? document.caretRangeFromPoint(e.clientX, e.clientY) : null;
      if (at && area.contains(at.startContainer)) range = at;
      placeImage(file);
    });
    const wrap = h('div', { class: `rte${small ? ' rte-small' : ''}` },
      h('div', { class: 'rte-bar' },
        cmd(h('b', {}, 'B'), 'bold', 'Bold'), cmd(h('i', {}, 'I'), 'italic', 'Italic'), cmd(h('u', {}, 'U'), 'underline', 'Underline'),
        cmd(h('span', {}, 'x', h('sup', {}, '2')), 'superscript', 'Superscript'),
        cmd(h('span', {}, 'x', h('sub', {}, '2')), 'subscript', 'Subscript'),
        h('span', { class: 'rte-sep', 'aria-hidden': 'true' }),
        wrapCode, cmd(icon('eraser'), 'removeFormat', 'Clear formatting'), pictureBtn, fileInput),
      area);
    wrap.setValue = fill;
    return wrap;
  }

  async uploadImage(file) {
    if (file.size > 10 * 1024 * 1024) throw new Error('The picture is larger than 10 MB.');
    const img = await api('POST', `/api/jobs/${this.job.id}/images`, file,
      { 'X-Filename': encodeURIComponent(file.name || 'picture') });
    this.job.quiz.images[img.name] = img.mime;
    return img;
  }

  renderPreview() {
    const q = this.selected;
    if (!q || !this.previewEl) return;
    this.previewEl.innerHTML = this.imgUrl(studentView(q));
    typeset(this.previewEl);
  }

  async duplicate(q) {
    await this.flush();
    try {
      const copy = await api('POST', `/api/jobs/${this.job.id}/questions/${q.id}/duplicate`);
      this.questions.splice(this.questions.indexOf(q) + 1, 0, copy);
      this.selectedId = copy.id;
      this.renderList();
      this.renderMeta();
      this.renderEditor();
      toast('Question duplicated.');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  async remove(q) {
    clearTimeout(this.timers.get(q.id));
    this.pending.delete(q.id);
    try {
      await api('DELETE', `/api/jobs/${this.job.id}/questions/${q.id}`);
    } catch (err) {
      toast(err.message, 'error');
      return;
    }
    const i = this.questions.indexOf(q);
    this.questions.splice(i, 1);
    const next = this.questions[i] || this.questions[i - 1];
    this.selectedId = next && next.id;
    this.renderList();
    this.renderMeta();
    this.renderEditor();
    toast('Question deleted.');
  }
}

// Carries answers across when the type changes, so nothing typed is lost.
function changeType(q, type) {
  const out = { type };
  const blank = () => ({ html: '', text: '', correct: false, feedback: '' });
  if (type === 'multichoice' && !q.choices.length) {
    if (q.type === 'truefalse') {
      out.choices = [true, false].map((v) => ({ ...blank(), html: v ? 'True' : 'False', text: v ? 'True' : 'False', correct: q.true_answer === v }));
    } else if (q.type === 'shortanswer' && q.answers.length) {
      out.choices = [{ ...blank(), html: esc(q.answers[0]), text: q.answers[0], correct: true }, blank(), blank(), blank()];
    } else {
      out.choices = [blank(), blank(), blank(), blank()];
    }
  }
  if (type === 'truefalse' && q.true_answer == null) {
    const right = q.choices.find((c) => c.correct);
    if (right) out.true_answer = /^\s*t/i.test(right.text);
  }
  if (type === 'shortanswer' && !q.answers.length) {
    out.answers = q.choices.filter((c) => c.correct).map((c) => c.text).filter(Boolean);
  }
  if (type === 'numerical' && !q.numeric) out.numeric = [null, 0];
  // Gap questions edit [[...]] brackets, as cloze does before it is saved.
  if (GAP_TYPES.includes(type) && q.type === 'cloze') out.stem_html = codesToBrackets(q.stem_html);
  if (type === 'ordering' && !(q.items || []).length) {
    out.items = q.choices.length ? q.choices.map((c) => c.text).filter(Boolean)
      : q.answers.length ? q.answers.slice() : ['', '', ''];
  }
  if (type === 'multichoice' && q.type === 'ordering' && !q.choices.length && (q.items || []).length) {
    out.choices = q.items.map((t, i) => ({ html: esc(t), text: t, correct: i === 0, feedback: '' }));
  }
  if (type === 'matching' && !q.pairs.length) out.pairs = [['', ''], ['', ''], ['', '']];
  return out;
}

// ---- cloze: Moodle codes <-> the [[...]] syntax people write -----------------

const CLOZE_CODE = /\{\d*:([A-Z_]+):((?:\\.|[^}\\])*)\}/g;

function clozeParts(body) {
  return body.split(/(?<!\\)~/).map((o) => {
    const fb = o.search(/(?<!\\)#/);
    let t = fb >= 0 ? o.slice(0, fb) : o;
    const weight = t.match(/^(=|%-?\d+(?:\.\d+)?%)?/)[0];
    t = t.slice(weight.length).replace(/\\(.)/g, '$1');
    return { t, right: weight === '=' || weight === '%100%', plain: (weight === '=' || weight === '') && fb < 0 };
  });
}

// {1:MULTICHOICE:=a~b} -> [[*a, b]] when nothing would be lost; other codes stay as they are.
function codesToBrackets(html) {
  return (html || '').replace(CLOZE_CODE, (code, kind, body) => {
    const parts = clozeParts(body);
    if (!parts.every((p) => p.plain)) return code;
    // Answers containing commas need the ||| separator, even when there is only one.
    const join = (list) => (list.some((x) => x.includes(','))
      ? list.join(' ||| ') + (list.length === 1 ? ' |||' : '') : list.join(', '));
    if (/^(MULTICHOICE|MC)$/.test(kind)) return `[[${join(parts.map((p) => (p.right ? '*' : '') + p.t))}]]`;
    if (/^(SHORTANSWER|SA|MW)$/.test(kind) && parts.every((p) => p.right)) return `[[${join(parts.map((p) => p.t))}]]`;
    if (/^(NUMERICAL|NM)$/.test(kind) && parts.length === 1 && parts[0].right) {
      const [v, tol] = parts[0].t.split(':');
      return `[[${v}${tol && Number(tol) ? ` ± ${tol}` : ''}]]`;
    }
    return code;
  });
}

// ---- student view -----------------------------------------------------------

function clozeView(html) {
  return html
    .replace(CLOZE_CODE, (_, kind, body) => {
      const opts = clozeParts(body);
      const answer = opts.filter((o) => o.right).map((o) => o.t.split(':')[0]).join(' / ') || '?';
      if (/^(MULTICHOICE|MC)/.test(kind)) return `<span class="pv-blank" title="${opts.map((o) => o.t).join(', ')}">▾ ${answer}</span>`;
      return `<span class="pv-blank">${answer}</span>`;
    })
    // Blanks typed since the last save, still in [[...]] form.
    .replace(/\[\[(.+?)\]\]/g, (_, inner) => {
      const opts = inner.split(inner.includes('|||') ? '|||' : ',').map((o) => o.trim());
      const starred = opts.filter((o) => o.startsWith('*'));
      return starred.length ? `<span class="pv-blank">▾ ${starred.map((o) => o.slice(1)).join(' / ')}</span>`
        : `<span class="pv-blank">${opts.join(' / ')}</span>`;
    });
}

// [[Tokyo]] or [[*Tokyo, Osaka]] -> the answer, and any wrong words it brings.
function gapAnswer(inner) {
  const d = document.createElement('div');
  d.innerHTML = inner;
  const text = (d.textContent || '').trim();
  const opts = (text.includes('|||') ? text.split('|||') : text.split(',')).map((o) => o.trim());
  const starred = opts.filter((o) => o.startsWith('*') || o.endsWith('*'));
  if (!starred.length) return [text, []];
  const bare = (o) => o.replace(/^\*|\*$/g, '').trim();
  return [bare(starred[0]), opts.filter((o) => o !== starred[0]).map(bare).filter(Boolean)];
}

function gapView(q) {
  const words = [];
  const add = (w) => { if (w && !words.includes(w)) words.push(w); };
  const drag = q.type === 'ddwtos';
  const html = q.stem_html.replace(/\[\[(.+?)\]\]/gs, (_, inner) => {
    const [answer, extras] = gapAnswer(inner);
    add(answer);
    extras.forEach(add);
    return `<span class="pv-blank${drag ? ' pv-drop' : ''}">${drag ? '' : '▾ '}${esc(answer) || '?'}</span>`;
  });
  (q.distractors || []).forEach((w) => add(w.trim()));
  const bank = words.map((w) => `<span class="pv-chip">${esc(w)}</span>`).join('');
  return html + `<div class="pv-bank"><span class="muted small">${drag ? 'Words to drag' : 'Choices in every drop-down'}:</span> ${bank}</div>`;
}

function studentView(q) {
  let out = q.type === 'cloze' ? clozeView(q.stem_html) : GAP_TYPES.includes(q.type) ? gapView(q) : q.stem_html;
  if (!stripTags(out) && !/<img/.test(out)) out = '<p class="muted">(no question text yet)</p>';
  if (q.type === 'multichoice') {
    const label = (i) => (q.answer_numbering === 'ABCD' ? `${String.fromCharCode(65 + i)}.`
      : q.answer_numbering === '123' ? `${i + 1}.` : q.answer_numbering === 'none' ? '' : `${String.fromCharCode(97 + i)}.`);
    out += '<ul class="pv-opts">' + q.choices.map((c, i) => `<li class="${c.correct ? 'right' : ''}">
      <span class="pv-lab">${label(i)}</span><span>${c.html || '<span class="muted">(empty)</span>'}</span>
      ${c.correct ? `<span class="pv-tick">${svg('check')}</span>` : ''}</li>`).join('') + '</ul>';
    if (!q.single) out += '<p class="muted small">Select one or more.</p>';
  } else if (q.type === 'truefalse') {
    out += '<ul class="pv-opts">' + [true, false].map((v) => `<li class="${q.true_answer === v ? 'right' : ''}">
      <span>${v ? 'True' : 'False'}</span>${q.true_answer === v ? `<span class="pv-tick">${svg('check')}</span>` : ''}</li>`).join('') + '</ul>';
  } else if (q.type === 'shortanswer') {
    out += `<div class="pv-box">Answer box · accepts: ${q.answers.filter(Boolean).map(esc).join(', ') || '—'}${q.case_sensitive ? ' (capitals must match)' : ''}</div>`;
  } else if (q.type === 'numerical') {
    const [v, tol] = q.numeric || [];
    const unit = q.unit ? ` ${esc(q.unit)} (unit optional)` : '';
    out += `<div class="pv-box">Answer box · accepts: ${v ?? '—'}${tol ? ` ± ${tol}` : ''}${unit}</div>`;
  } else if (q.type === 'ordering') {
    const items = (q.items || []).filter((t) => t.trim());
    out += '<ol class="pv-order">' + items.map((t) => `<li>${esc(t)}</li>`).join('') + '</ol>'
      + '<p class="muted small">Right order shown; students get the items shuffled.</p>';
  } else if (q.type === 'essay') {
    out += '<div class="pv-box">Students write their answer here.</div>';
  } else if (q.type === 'matching') {
    out += '<table><tbody>' + q.pairs.filter((p) => stripTags(p[0]) || /<img/.test(p[0]))
      .map(([l, r]) => `<tr><td>${l}</td><td><span class="pv-blank">▾ ${esc(r)}</span></td></tr>`).join('') + '</tbody></table>';
  }
  return out;
}
