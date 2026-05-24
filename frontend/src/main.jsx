import React from 'react';
import { createRoot } from 'react-dom/client';
import { Brain, Database, Play, ShieldCheck, Waypoints } from 'lucide-react';
import './styles.css';

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000';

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

function App() {
  const [tab, setTab] = React.useState('direct');
  const [health, setHealth] = React.useState(null);

  React.useEffect(() => {
    fetch(`${API_BASE}/api/health`).then((res) => res.json()).then(setHealth).catch(() => setHealth({ ok: false }));
  }, []);

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <h1>NL2SQL Agent Learning Demo</h1>
          <p>用 trace 看懂：模型负责决策，工具负责事实，程序负责安全边界。</p>
        </div>
        <div className={`health ${health?.ok ? 'ok' : 'bad'}`}>
          {health?.ok ? `后端已连接 · ${health.llm_mode} · ${health.model}` : '后端未连接'}
        </div>
      </header>

      <nav className="tabs" aria-label="Demo tabs">
        <button className={tab === 'direct' ? 'active' : ''} onClick={() => setTab('direct')}><Brain size={18} /> Direct LLM</button>
        <button className={tab === 'migration' ? 'active' : ''} onClick={() => setTab('migration')}><Waypoints size={18} /> Migration Agent</button>
        <button className={tab === 'data' ? 'active' : ''} onClick={() => setTab('data')}><Database size={18} /> Data Agent</button>
      </nav>

      {tab === 'direct' && <DirectLLM />}
      {tab === 'migration' && <MigrationAgent />}
      {tab === 'data' && <DataAgent />}
    </main>
  );
}

function DirectLLM() {
  const [input, setInput] = React.useState(samples.direct);
  const [result, setResult] = React.useState(null);
  const [loading, setLoading] = React.useState(false);

  async function run() {
    setLoading(true);
    setResult(null);
    const res = await post('/api/direct', { input_text: input });
    setResult(res);
    setLoading(false);
  }

  return (
    <section className="workspace">
      <Editor title="Oracle SQL / DDL" value={input} onChange={setInput} onRun={run} loading={loading} />
      <Panel title="直接模型输出" icon={<Brain size={18} />}>
        <pre>{result?.output || '点击运行后，观察没有工具校验的模型输出。'}</pre>
        {result?.learning_note && <p className="note">{result.learning_note}</p>}
      </Panel>
    </section>
  );
}

function MigrationAgent() {
  const [input, setInput] = React.useState(samples.migration);
  const [result, setResult] = React.useState(null);
  const [loading, setLoading] = React.useState(false);

  async function run() {
    setLoading(true);
    setResult(null);
    const res = await post('/api/migration-agent', { input_text: input });
    setResult(res);
    setLoading(false);
  }

  return (
    <section className="workspace">
      <Editor title="迁移任务输入" value={input} onChange={setInput} onRun={run} loading={loading} />
      <TracePanel result={result} empty="点击运行后，查看 Agent 如何分类、查元数据、校验、执行并收敛。" />
    </section>
  );
}

function DataAgent() {
  const [catalog, setCatalog] = React.useState(null);
  const [system, setSystem] = React.useState('spdb_core');
  const [schemaName, setSchemaName] = React.useState('dwd');
  const [table, setTable] = React.useState('dwd_trade_flow');
  const [question, setQuestion] = React.useState(samples.question);
  const [result, setResult] = React.useState(null);
  const [loading, setLoading] = React.useState(false);

  React.useEffect(() => {
    fetch(`${API_BASE}/api/catalog`).then((res) => res.json()).then(setCatalog);
  }, []);

  const schemas = catalog?.[system] || {};
  const tables = schemas?.[schemaName] || {};

  async function run() {
    setLoading(true);
    setResult(null);
    const res = await post('/api/data-agent', {
      question,
      system,
      schema_name: schemaName,
      table
    });
    setResult(res);
    setLoading(false);
  }

  return (
    <section className="workspace">
      <div className="inputPanel">
        <div className="fieldGrid">
          <label>系统<select value={system} onChange={(e) => setSystem(e.target.value)}>{Object.keys(catalog || {}).map((name) => <option key={name}>{name}</option>)}</select></label>
          <label>Schema<select value={schemaName} onChange={(e) => { setSchemaName(e.target.value); setTable(Object.keys(schemas[e.target.value] || {})[0] || ''); }}>{Object.keys(schemas).map((name) => <option key={name}>{name}</option>)}</select></label>
          <label>表<select value={table} onChange={(e) => setTable(e.target.value)}>{Object.keys(tables).map((name) => <option key={name}>{name}</option>)}</select></label>
        </div>
        <textarea value={question} onChange={(e) => setQuestion(e.target.value)} />
        <button className="run" onClick={run} disabled={loading}><Play size={18} /> {loading ? '运行中' : '运行 Data Agent'}</button>
      </div>
      <TracePanel result={result} empty="选择表并提问，观察 Agent 如何用当前表元数据约束 SQL 生成。" />
    </section>
  );
}

function Editor({ title, value, onChange, onRun, loading }) {
  return (
    <div className="inputPanel">
      <div className="panelHeader"><h2>{title}</h2></div>
      <textarea value={value} onChange={(event) => onChange(event.target.value)} />
      <button className="run" onClick={onRun} disabled={loading}><Play size={18} /> {loading ? '运行中' : '运行'}</button>
    </div>
  );
}

function TracePanel({ result, empty }) {
  return (
    <Panel title="Agent Trace Viewer" icon={<ShieldCheck size={18} />}>
      {!result && <p className="placeholder">{empty}</p>}
      {result?.trace?.map((item) => <TraceItem item={item} key={item.step} />)}
      {result?.final_answer && (
        <div className="final">
          <h3>最终结果</h3>
          <pre>{JSON.stringify(result.final_answer, null, 2)}</pre>
        </div>
      )}
    </Panel>
  );
}

function TraceItem({ item }) {
  return (
    <article className="traceItem">
      <div className="traceTitle">
        <span>Step {item.step}</span>
        <strong>{item.next_action === 'tool' ? item.tool_name : 'final'}</strong>
      </div>
      <p>{item.thought_summary}</p>
      <p className="why">{item.why_next}</p>
      {item.tool_args && <pre>{JSON.stringify(item.tool_args, null, 2)}</pre>}
      {item.tool_result && <pre>{JSON.stringify(item.tool_result, null, 2)}</pre>}
    </article>
  );
}

function Panel({ title, icon, children }) {
  return (
    <div className="panel">
      <div className="panelHeader">{icon}<h2>{title}</h2></div>
      {children}
    </div>
  );
}

async function post(path, body) {
  const response = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  });
  if (!response.ok) {
    return { final_answer: { status: 'failed', message: await response.text() } };
  }
  return response.json();
}

createRoot(document.getElementById('root')).render(<App />);
