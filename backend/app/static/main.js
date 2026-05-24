const samples = {
  direct: `SELECT c.cust_id,
       NVL(SUM(t.amount), 0) total_amount
FROM dwd_trade_flow t, ods_customer c
WHERE t.cust_id = c.cust_id
  AND t.trade_date >= DATE '2026-05-01'
  AND t.trade_date < DATE '2026-06-01'
GROUP BY c.cust_id
WHERE ROWNUM <= 10`,
  migration: `SELECT cust_id,
       NVL(SUM(amount), 0) total_amount
FROM dwd_trade_flow
WHERE trade_date >= DATE '2026-05-01'
  AND trade_date < DATE '2026-06-01'
GROUP BY cust_id`,
  question: '统计 2026 年 5 月每个客户的交易金额汇总'
};

const state = { catalog: null };

document.getElementById('directInput').value = samples.direct;
document.getElementById('migrationInput').value = samples.migration;
document.getElementById('questionInput').value = samples.question;

document.querySelectorAll('.tabs button').forEach((button) => {
  button.addEventListener('click', () => {
    document.querySelectorAll('.tabs button').forEach((item) => item.classList.remove('active'));
    document.querySelectorAll('.workspace').forEach((item) => item.classList.add('hidden'));
    button.classList.add('active');
    document.getElementById(button.dataset.tab).classList.remove('hidden');
  });
});

document.getElementById('directRun').addEventListener('click', async () => {
  const output = document.getElementById('directOutput');
  output.textContent = '运行中...';
  const result = await post('/api/direct', { input_text: document.getElementById('directInput').value });
  output.textContent = `${result.output || ''}\n\n${result.learning_note || ''}`;
});

document.getElementById('migrationRun').addEventListener('click', async () => {
  const box = document.getElementById('migrationTrace');
  box.textContent = '运行中...';
  const result = await post('/api/migration-agent', { input_text: document.getElementById('migrationInput').value });
  renderTrace(box, result);
});

document.getElementById('dataRun').addEventListener('click', async () => {
  const box = document.getElementById('dataTrace');
  box.textContent = '运行中...';
  const result = await post('/api/data-agent', {
    question: document.getElementById('questionInput').value,
    system: document.getElementById('systemSelect').value,
    schema_name: document.getElementById('schemaSelect').value,
    table: document.getElementById('tableSelect').value
  });
  renderTrace(box, result);
});

async function init() {
  const health = await fetch('/api/health').then((res) => res.json()).catch(() => ({ ok: false }));
  const healthBox = document.getElementById('health');
  healthBox.textContent = health.ok ? `后端已连接 · ${health.llm_mode} · ${health.model}` : '后端未连接';
  healthBox.classList.add(health.ok ? 'ok' : 'bad');

  state.catalog = await fetch('/api/catalog').then((res) => res.json());
  fillSystems();
}

function fillSystems() {
  const systemSelect = document.getElementById('systemSelect');
  systemSelect.innerHTML = Object.keys(state.catalog).map((name) => `<option>${name}</option>`).join('');
  systemSelect.value = 'spdb_core';
  systemSelect.addEventListener('change', fillSchemas);
  fillSchemas();
}

function fillSchemas() {
  const system = document.getElementById('systemSelect').value;
  const schemaSelect = document.getElementById('schemaSelect');
  const schemas = Object.keys(state.catalog[system] || {});
  schemaSelect.innerHTML = schemas.map((name) => `<option>${name}</option>`).join('');
  if (schemas.includes('dwd')) schemaSelect.value = 'dwd';
  schemaSelect.onchange = fillTables;
  fillTables();
}

function fillTables() {
  const system = document.getElementById('systemSelect').value;
  const schemaName = document.getElementById('schemaSelect').value;
  const tableSelect = document.getElementById('tableSelect');
  const tables = Object.keys(state.catalog[system]?.[schemaName] || {});
  tableSelect.innerHTML = tables.map((name) => `<option>${name}</option>`).join('');
  if (tables.includes('dwd_trade_flow')) tableSelect.value = 'dwd_trade_flow';
}

function renderTrace(container, result) {
  container.className = '';
  container.innerHTML = '';
  (result.trace || []).forEach((item) => {
    const article = document.createElement('article');
    article.className = 'traceItem';
    article.innerHTML = `
      <div class="traceTitle"><span>Step ${item.step}</span><strong>${item.next_action === 'tool' ? item.tool_name : 'final'}</strong></div>
      <p>${escapeHtml(item.thought_summary || '')}</p>
      <p class="why">${escapeHtml(item.why_next || '')}</p>
      <pre>${escapeHtml(JSON.stringify(item.tool_args || item.final_answer || {}, null, 2))}</pre>
      ${item.tool_result ? `<pre>${escapeHtml(JSON.stringify(item.tool_result, null, 2))}</pre>` : ''}
    `;
    container.appendChild(article);
  });
  const final = document.createElement('div');
  final.className = 'final';
  final.innerHTML = `<h3>最终结果</h3><pre>${escapeHtml(JSON.stringify(result.final_answer || {}, null, 2))}</pre>`;
  container.appendChild(final);
}

async function post(path, body) {
  const response = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  });
  if (!response.ok) return { final_answer: { status: 'failed', message: await response.text() } };
  return response.json();
}

function escapeHtml(value) {
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

init();
