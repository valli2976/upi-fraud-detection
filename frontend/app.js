// The token stays in memory only; reloading the page signs you out.
let token = null, role = null, offset = 0, timer = null;
const $ = id => document.getElementById(id);
const LIMIT = 25;

async function api(path, options = {}) {
  const response = await fetch('/api' + path, {
    ...options,
    headers: { ...options.headers, ...(token && { Authorization: 'Bearer ' + token }) },
  });
  if (!response.ok) {
    if (response.status === 401 && token) signOut();
    throw new Error((await response.json().catch(() => ({}))).detail || response.statusText);
  }
  return response.json();
}

function signOut() {
  token = null; clearInterval(timer);
  $('app').hidden = true; $('loginPage').hidden = false;
}

// textContent everywhere, so stored values are never run as HTML
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function table(node, rows) {
  const head = el('tr');
  ['Transaction', 'User', 'Amount (₹)', 'Risk', 'Score', 'Why', 'Verdict']
    .forEach(h => head.append(el('th', h)));
  node.replaceChildren(head, ...rows.map(r => {
    const tr = el('tr');
    [r.txn_id, r.user_id, r.amount, r.risk, r.score, r.explanation || '-']
      .forEach(v => tr.append(el('td', v)));
    const verdict = el('td', r.confirmed_fraud === null ? '' : r.confirmed_fraud ? 'Fraud ' : 'Genuine ');
    for (const [label, value] of [['Fraud', true], ['Genuine', false]]) {
      const button = el('button', label);
      button.onclick = () => run(async () => {
        await api(`/transactions/${encodeURIComponent(r.txn_id)}/label`, {
          method: 'PATCH', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ confirmed_fraud: value }),
        });
        verdict.firstChild.textContent = label + ' ';
      });
      verdict.append(button);
    }
    if (verdict.firstChild.nodeType !== Node.TEXT_NODE) verdict.prepend('');
    tr.append(verdict);
    return tr;
  }));
}

async function run(task) {
  try { $('message').textContent = ''; await task(); }
  catch (error) { $('message').textContent = error.message; }
}

async function overview() {
  const s = await api('/stats');
  $('cards').replaceChildren(...[
    ['Processed', s.total], ['Flagged', s.flagged], ['Not flagged', s.not_flagged],
    ['Flag rate', (s.flag_rate * 100).toFixed(2) + '%'],
  ].map(([name, value]) => {
    const card = el('div', name, 'card');
    card.append(el('b', value));
    return card;
  }));
  $('chart').replaceChildren(...Object.entries(s.risk).map(([name, count]) => {
    const row = el('div', undefined, 'bar');
    const bar = el('i', undefined, name);
    bar.style.width = (s.total ? 60 * count / s.total : 0) + '%';
    row.append(el('span', `${name}: ${count}`), bar);
    return row;
  }));
  table($('recent'), (await api('/transactions?risk=High&limit=10')).items);
  if (role === 'admin') {
    const m = await api('/monitoring');
    const show = v => v ?? 'not enough data';
    $('monitor').textContent =
      `Latency p50 ${show(m.latency_ms_p50)} ms, p95 ${show(m.latency_ms_p95)} ms. ` +
      `Reviewed ${m.reviewed}: precision ${show(m.reviewed_precision)}, recall ${show(m.reviewed_recall)}. ` +
      `Amount drift (PSI) ${show(m.amount_drift_psi)}.`;
    await loadAdminLogs();
  }
}


async function loadAdminLogs() {
  const alerts = await api('/alerts?limit=50');
  const alertTable = $('alerts');
  const ah = el('tr');
  ['Transaction', 'Amount (₹)', 'Score', 'Explanation', 'Status', 'Update'].forEach(v => ah.append(el('th', v)));
  alertTable.replaceChildren(ah, ...alerts.map(a => {
    const tr = el('tr');
    [a.txn_id, a.amount, a.score, a.explanation || '-', a.status].forEach(v => tr.append(el('td', v)));
    const cell = el('td');
    const select = document.createElement('select');
    for (const status of ['OPEN', 'REVIEWED', 'FALSE_POSITIVE']) {
      const option = el('option', status); option.value = status; option.selected = status === a.status; select.append(option);
    }
    const save = el('button', 'Save');
    save.onclick = () => run(async () => {
      await api(`/alerts/${encodeURIComponent(a.txn_id)}/status?status=${encodeURIComponent(select.value)}`, { method: 'PATCH' });
      await loadAdminLogs();
    });
    cell.append(select, save); tr.append(cell); return tr;
  }));
  const audit = await api('/audit?limit=100');
  const auditTable = $('audit');
  const head = el('tr');
  ['Time', 'User', 'Action', 'Detail'].forEach(v => head.append(el('th', v)));
  auditTable.replaceChildren(head, ...audit.map(a => {
    const tr = el('tr');
    [new Date(a.at).toLocaleString(), a.user, a.action, a.detail || '-'].forEach(v => tr.append(el('td', v)));
    return tr;
  }));
}

async function search() {
  const params = new URLSearchParams([...new FormData($('search'))].filter(([, v]) => v));
  params.set('limit', LIMIT); params.set('offset', offset);
  const data = await api('/transactions?' + params);
  $('count').textContent = `${data.total} matches`;
  table($('results'), data.items);
  $('prev').disabled = offset === 0;
  $('next').disabled = offset + LIMIT >= data.total;
}

$('login').onsubmit = event => {
  event.preventDefault();
  run(async () => {
    const data = await api('/auth/token', { method: 'POST', body: new URLSearchParams(new FormData(event.target)) });
    token = data.access_token; role = data.role;
    event.target.reset();
    $('loginPage').hidden = true; $('app').hidden = false;
    $('userRole').textContent = role === 'admin' ? 'Administrator' : 'Analyst';
    document.querySelectorAll('.admin-nav').forEach(n => n.hidden = role !== 'admin');
    $('monitorPanel').hidden = role !== 'admin';
    offset = 0;
    await overview(); await search();
    timer = setInterval(() => run(overview), 10000);
  });
};
$('search').onsubmit = event => { event.preventDefault(); offset = 0; run(search); };
$('prev').onclick = () => { offset -= LIMIT; run(search); };
$('next').onclick = () => { offset += LIMIT; run(search); };


// Sidebar navigation: show one workspace page at a time.
const pageNames = {
  dashboardView: ['OVERVIEW', 'Dashboard overview'],
  transactionsView: ['TRANSACTIONS', 'Transaction explorer'],
  alertsView: ['ALERTS', 'Alert history'],
  auditView: ['AUDIT LOG', 'Administrator audit log'],
};
function showView(viewId) {
  if ((viewId === 'alertsView' || viewId === 'auditView') && role !== 'admin') return;
  document.querySelectorAll('.view-panel').forEach(panel => panel.hidden = panel.id !== viewId);
  document.querySelectorAll('.nav-item').forEach(button => button.classList.toggle('active', button.dataset.view === viewId));
  const labels = pageNames[viewId] || pageNames.dashboardView;
  $('currentSection').textContent = labels[0];
  $('pageTitle').textContent = labels[1];
  if (viewId === 'transactionsView') run(search);
  if (viewId === 'alertsView' || viewId === 'auditView') run(loadAdminLogs);
}
document.querySelectorAll('.nav-item').forEach(button => button.addEventListener('click', () => showView(button.dataset.view)));
document.querySelectorAll('[data-view-link]').forEach(button => button.addEventListener('click', () => showView(button.dataset.viewLink)));
$('signOut').addEventListener('click', signOut);
