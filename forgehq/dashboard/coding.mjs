const el = id => document.getElementById(id);
try { el('session').value = sessionStorage.getItem('forgehq-session') || ''; } catch {}
let proposal;
let activeFolder = '';
async function loadWorkspaces() {
  const items = await getJson('/coding/workspaces');
  const list = el('workspace-list');
  list.replaceChildren();
  for (const item of items) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'workspace-card';
    button.setAttribute('aria-pressed', String(item.folder === activeFolder));
    button.append(document.createTextNode(item.name));
    const detail = document.createElement('span');
    detail.textContent = item.adapter + ' / ' + item.folder;
    button.append(detail);
    button.onclick = () => {
      activeFolder = item.folder;
      el('workspace-name').value = item.name;
      el('coding-form').elements.folder.value = item.folder;
      el('adapter').value = item.adapter;
      el('model').value = item.model;
      updateModelPlaceholder();
      previewFiles();
      drawAgent("idle");
      list.querySelectorAll('button').forEach(node => node.setAttribute('aria-pressed', String(node === button)));
      setStatus('Workspace selected. Describe the change you want to make.');
    };
    list.append(button);
  }
  if (!items.length) list.textContent = 'No saved workspaces yet. Enter a project folder and save it to get started.';
}
el('refresh-workspaces').onclick = () => busy(loadWorkspaces);
el('save-workspace').onclick = () => busy(async () => {
  const saved = await call('/coding/workspaces', {name: el('workspace-name').value.trim(), folder: el('coding-form').elements.folder.value.trim(), adapter: el('adapter').value, model: el('model').value.trim() || null});
  activeFolder = saved.folder;
  await loadWorkspaces();
  setStatus('Workspace saved. Your project files are unchanged.', 'ok');
});

function formatTestRun(result) {
  const label = result.run_id ? 'Run ' + result.run_id + ' · ' : '';
  const code = Number.isInteger(result.exit_code) ? ' (exit ' + result.exit_code + ')' : '';
  const image = result.image ? ' [' + result.image + ']' : '';
  const cmd = result.command ? '\n' + JSON.stringify(result.command) : '';
  const output = result.output ? '\n' + result.output : '';
  const note = result.note ? '\n' + result.note : '';
  return label + result.status + code + image + cmd + output + note;
}

function setProposalActionsVisible(visible) {
  el('run-tests').hidden = !visible;
  el('approve').hidden = !visible;
  el('reject').hidden = !visible;
}

async function getJson(url) {
  const response = await fetch(url, {headers: {Authorization: 'Bearer ' + el('session').value}});
  if (!response.ok) throw new Error('Connect your local session first');
  return response.json();
}

async function call(url, body) {
  const response = await fetch(url, {
    method: 'POST',
    headers: {'Content-Type': 'application/json', Authorization: 'Bearer ' + el('session').value},
    body: JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Check the form fields');
  return result;
}

function setStatus(message, tone = 'info') {
  const node = el('status');
  node.textContent = message;
  node.style.color = tone === 'error' ? '#ffdce7' : tone === 'ok' ? '#a4edcd' : '#ffcf95';
}

function updateModelPlaceholder() {
  const adapter = el('adapter').value;
  el('model').placeholder = adapter === 'ollama' ? 'qwen3.5:4b' : 'Optional — leave blank for CLI default';
}

el('adapter').onchange = () => { updateModelPlaceholder(); drawAgent('idle'); };
updateModelPlaceholder();

let progressTimer = null;
let progressStarted = 0;

function formatClock(seconds) {
  const whole = Math.max(0, Math.floor(seconds));
  return Math.floor(whole / 60) + ':' + String(whole % 60).padStart(2, '0');
}

function adapterTimeout(adapter) {
  return adapter === 'ollama' ? 180 : 240;
}

function startProgress(label, timeoutSeconds) {
  stopProgress();
  const wrap = el('progress-wrap');
  const bar = el('progress-bar');
  const fill = el('progress-fill');
  const text = el('progress-label');
  const clock = el('progress-time');
  progressStarted = Date.now();
  bar.setAttribute('aria-valuemax', String(timeoutSeconds));
  text.textContent = label;
  wrap.hidden = false;
  const tick = () => {
    const elapsed = (Date.now() - progressStarted) / 1000;
    const pct = 35; // Indeterminate activity, never a fabricated completion percentage.
    fill.style.width = pct.toFixed(1) + '%';
    bar.removeAttribute('aria-valuenow');
    clock.textContent = 'Elapsed ' + formatClock(elapsed);
  };
  tick();
  progressTimer = setInterval(tick, 250);
}

function stopProgress() {
  if (progressTimer !== null) {
    clearInterval(progressTimer);
    progressTimer = null;
  }
  el('progress-wrap').hidden = true;
  el('progress-fill').style.width = '0%';
}

let actionBusy = false;
async function busy(action) {
  if (actionBusy) return;
  actionBusy = true;
  el('project-work').querySelectorAll('button').forEach(b => b.disabled = true);
  try { await action(); } catch (error) { setStatus(error.message, 'error'); }
  finally {
    actionBusy = false;
    stopProgress();
    el('project-work').querySelectorAll('button').forEach(b => b.disabled = false);
  }
}

async function loadImages(announce = false) {
  const data = await getJson('/coding/test-images');
  const datalist = el('test-image-options');
  datalist.replaceChildren();
  const names = data.images && data.images.length ? data.images : [data.default || 'python:3.12-slim'];
  for (const name of names) {
    const opt = document.createElement('option');
    opt.value = name;
    datalist.append(opt);
  }
  if (announce) {
    el('status').textContent = data.available
      ? 'Found ' + data.images.length + ' local Docker image(s).'
      : 'Docker is unavailable. Showing default image ' + (data.default || 'python:3.12-slim') + '.';
  }
}

async function loadProposals(announce = false) {
  const proposals = await getJson('/coding/proposals');
  const container = el('saved-proposals');
  container.replaceChildren();
  for (const item of proposals) {
    const row = document.createElement('div');
    row.style.cssText = 'display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:8px 0;border-bottom:1px solid var(--line)';
    const summary = document.createElement('span');
    const files = item.files.map(f => f.operation.toUpperCase() + ' ' + f.name).join(', ');
    const testInfo = item.test_count ? ' · ' + item.test_count + ' test run(s), last: ' + item.last_test_status : '';
    const interrupted = item.interrupted ? ' · INTERRUPTED' : '';
    summary.textContent = item.status.toUpperCase() + interrupted + ' · ' + item.folder + ' · ' + files + testInfo;
    const open = document.createElement('button');
    open.type = 'button';
    open.textContent = 'Open';
    open.onclick = () => busy(async () => {
      const full = await getJson('/coding/proposals/' + item.id);
      proposal = full;
      showSummary('');
      el('diff').textContent = full.diff || 'No changes proposed.';
      const historyText = (full.tests || []).map(formatTestRun).join('\n\n');
      el('test-results').textContent = historyText;
      el('review').hidden = false;
      const editable = full.status === 'pending' && !full.interrupted && !full.office_task;
      setProposalActionsVisible(editable);
      el('status').textContent = editable
        ? 'Reopened pending proposal ' + full.id.slice(0, 8) + '. Review diff and test results before approving.'
        : 'Viewing ' + full.status + (full.interrupted ? ' (interrupted)' : '') + ' proposal ' + full.id.slice(0, 8) + '.';
    });
    row.append(summary, open);
    container.append(row);
  }
  if (announce) {
    el('status').textContent = proposals.length
      ? 'Loaded ' + proposals.length + ' saved proposal(s).'
      : 'No saved standalone proposals found.';
  }
}

el('load-images').onclick = () => busy(() => loadImages(true));
el('load-proposals').onclick = () => busy(() => loadProposals(true));

el('run-tests').onclick = () => busy(async () => {
  if (!proposal || !proposal.id) throw new Error('Generate or open a proposal first');
  let command;
  try { command = JSON.parse(el('test-command').value); } catch { throw new Error('Enter test arguments as a JSON array'); }
  if (!Array.isArray(command) || !command.length || command.some(arg => typeof arg !== 'string')) {
    throw new Error('Enter a nonempty array of string arguments');
  }
  const image = el('test-image').value.trim() || null;
  setStatus('Running tests on the proposed changes. Your project is unchanged.', 'info');
  startProgress('Running isolated tests in Docker…', 60);
  const result = await call('/coding/proposals/' + proposal.id + '/tests', {command, image});
  const text = formatTestRun(result);
  el('test-results').textContent = el('test-results').textContent
    ? text + '\n\n' + el('test-results').textContent
    : text;
  setStatus('Tests ' + result.status + '. Review results and changes before approval.', result.status === 'passed' ? 'ok' : 'info');
  loadProposals(false).catch(() => {});
});

el('load-recovery').onclick = () => busy(async () => {
  const reviews = await getJson('/coding/recovery');
  el('recoveries').replaceChildren();
  for (const review of reviews) {
    const block = document.createElement('section');
    const diff = document.createElement('pre');
    diff.textContent = review.diff;
    block.append(diff);
    for (const approve of [false, true]) {
      const button = document.createElement('button');
      button.textContent = approve ? 'Approve recovery and complete' : 'Restore originals';
      button.onclick = () => busy(async () => {
        const result = await call('/coding/proposals/' + review.id + '/recover', {approve});
        el('status').textContent = result.status;
        block.remove();
        loadProposals(false).catch(() => {});
      });
      block.append(button);
    }
    el('recoveries').append(block);
  }
  el('status').textContent = reviews.length
    ? 'Review interrupted changes below. Office tasks must be recovered from the office dashboard.'
    : 'No interrupted changes found.';
});

function adapterName(adapter) {
  if (adapter === 'antigravity') return 'Antigravity CLI';
  if (adapter === 'codex') return 'Codex CLI';
  return 'Local Ollama';
}

function showSummary(text) {
  const node = el('summary');
  node.textContent = text || '';
  node.hidden = !text;
}

el('coding-form').onsubmit = event => {
  event.preventDefault();
  busy(async () => {
    el('review').hidden = true;
    el('test-results').textContent = '';
    el('diff').textContent = '';
    showSummary('');
    const data = Object.fromEntries(new FormData(event.target));
    const chosenAdapter = data.adapter;
    const label = adapterName(chosenAdapter);
    if (chosenAdapter !== 'ollama') data.model = chosenAdapter + (data.model ? ':' + data.model : '');
    delete data.adapter;
    data.name = (data.name || '').trim();
    setStatus('Generating proposal with ' + label + '. Your project files are unchanged.', 'info');
    startProgress('Waiting for ' + label + ' response…', adapterTimeout(chosenAdapter));
    const job = await call('/coding/jobs', data);
    el('office-home').scrollIntoView({block: 'start'});
    try { sessionStorage.setItem('forgehq-studio-job', job.id); } catch {}
    proposal = await followJob(job.id);
    showSummary(proposal.summary || '');
    if (proposal.status === 'no_changes' || !proposal.id) {
      el('diff').textContent = 'No file changes proposed.';
      setProposalActionsVisible(false);
      el('review').hidden = true;
      setStatus('No changes proposed by ' + label + '.', 'ok');
      return;
    }
    el('diff').textContent = proposal.diff || 'No changes proposed.';
    el('review').hidden = !proposal.diff;
    setProposalActionsVisible(Boolean(proposal.diff));
    setStatus('Review the diff from ' + label + ' before approving.', 'ok');
    loadProposals(false).catch(() => {});
  });
};

for (const decision of ['approve', 'reject']) {
  el(decision).onclick = () => busy(async () => {
    if (!proposal || !proposal.id) throw new Error('Generate or open a proposal first');
    const result = await call('/coding/proposals/' + proposal.id, {approve: decision === 'approve'});
    el('status').textContent = result.status;
    drawAgent('idle');
    setProposalActionsVisible(false);
    loadProposals(false).catch(() => {});
  });
}

if (el('session').value) {
  loadImages(false).catch(() => {});
  loadWorkspaces().catch(() => {});
}


function drawAgent() {
  window.dispatchEvent(new Event('forgehq:jobs-changed'));
}
window.addEventListener('forgehq:session', () => {
  try { el('session').value = sessionStorage.getItem('forgehq-session') || ''; } catch {}
  loadWorkspaces().catch(error => setStatus(error.message, 'error'));
  loadImages(false).catch(() => {});
});

let previewSequence = 0;
async function previewFiles() {
  const sequence = ++previewSequence;
  const folder = el('coding-form').elements.folder.value.trim();
  el('project-files').textContent = '';
  if (!folder) return;
  el('file-status').textContent = 'Reading local file list…';
  try {
    const result = await call('/coding/files', {folder});
    if (sequence !== previewSequence) return;
    el('project-files').textContent = result.files.join('\n');
    el('file-status').textContent = result.files.length + ' files listed' + (result.truncated ? ' (preview limited to 300)' : '') + '. Hidden, linked and excluded files are omitted. AI context is selected separately when you start.';
  } catch (error) {
    if (sequence === previewSequence) el('file-status').textContent = error.message;
  }
}
el('refresh-files').onclick = previewFiles;
el('coding-form').elements.folder.addEventListener('change', previewFiles);

async function followJob(id) {
  const labels = {queued: 'Queued', reading: 'Reading project files', generating: 'Adapter is generating proposed changes', validating: 'Validating proposed changes', ready: 'Ready for review', failed: 'Job failed', interrupted: 'Job interrupted'};
  try {
    while (true) {
      const job = await getJson('/coding/jobs/' + id);
      progressStarted = job.started * 1000;
      const terminal = ['ready', 'failed', 'interrupted'].includes(job.status);
      const elapsed = formatClock((Date.now() / 1000) - job.started);
      setStatus((labels[job.status] || job.status) + ' · elapsed ' + elapsed + '. Changes require approval.');
      el('progress-label').textContent = labels[job.status] || job.status;
      drawAgent(terminal ? (job.result?.id ? 'reviewing' : 'idle') : 'working', job.model);
      if (terminal) {
        try { sessionStorage.removeItem('forgehq-studio-job'); } catch {}
        if (job.status !== 'ready') throw new Error(job.error || labels[job.status]);
        return job.result;
      }
      await new Promise(resolve => setTimeout(resolve, 750));
    }
  } catch (error) {
    drawAgent('checkpointed');
    setStatus('Status unavailable or job stopped: ' + error.message + '. Reload to reconnect; saved proposals remain available.', 'error');
    throw error;
  }
}
let rememberedJob;
try { rememberedJob = sessionStorage.getItem('forgehq-studio-job'); } catch {}
if (rememberedJob && el('session').value) busy(async () => {
  startProgress('Reconnecting to job…', 240);
  proposal = await followJob(rememberedJob);
  showSummary(proposal.summary || '');
  el('diff').textContent = proposal.diff || 'No file changes proposed.';
  el('review').hidden = !proposal.id;
  setProposalActionsVisible(Boolean(proposal.id));
  setStatus('Job finished. Review any proposed changes before approval.', 'ok');
});

window.addEventListener('forgehq:open-job', event => {
  const job = event.detail;
  if (job.folder) {
    el('coding-form').elements.folder.value = job.folder;
    previewFiles();
  }
  if (job.review) busy(async () => {
    proposal = await getJson('/coding/proposals/' + job.review);
    el('diff').textContent = proposal.diff;
    el('review').hidden = false;
    setProposalActionsVisible(proposal.status === 'pending' && !proposal.interrupted && !proposal.office_task);
    el('test-results').textContent = (proposal.tests || []).map(formatTestRun).join('\n\n');
    showSummary('');
    setStatus('Review all changes before approving.', 'ok');
  });
});
