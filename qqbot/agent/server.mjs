// Cloud agent runtime: one HTTP endpoint the QQ bot calls to run a DSH task.
// Spawns `dsh headless --json` (a fresh Session per run unless sessionId given),
// parses the NDJSON event stream, and exposes progress + final text.
//
//   POST /run            {task, sessionId?, timeoutMs?} -> {id}
//   GET  /run/:id        full run record (status, steps, tools, text)
//   GET  /runs?limit=10  recent runs
//   POST /run/:id/stop   kill the run
//   GET  /health         {ok, busy, queued, model}
import http from 'node:http';
import { spawn } from 'node:child_process';
import fs from 'node:fs';

const PORT = Number(process.env.PORT || 7788);
const HOST = process.env.HOST || '127.0.0.1';
const DSH = process.env.DSH_BIN || '/usr/local/bin/dsh';
const DSH_HOME = process.env.DSH_HOME || '/data/home';
const WORKDIR = process.env.AGENT_WORKDIR || '/data/work';
const MAX_CONCURRENT = Number(process.env.MAX_CONCURRENT || 1);
const DEFAULT_TIMEOUT = Number(process.env.DEFAULT_TIMEOUT_MS || 900000);
const MODEL = process.env.AGENT_MODEL || 'qwen3.8-flash';

const PREAMBLE = `你在这台阿里云 ECS 上，是「千问」QQ 机器人的运维 agent。
配置目录 /bot（宿主 /opt/qqbot-bot）：onebot_bot.py、personas.json、data/personas/*.md、data/persona_overrides.json。
容器 qqbot-group 是机器人本体，waylay 是 QQ 协议端（OneBot v11，127.0.0.1:3001）。
用 \`qqbotctl ps | logs <容器> [行数] | restart <容器> | exec <容器> -- <命令> | inspect <容器>\` 管它们；只动 qqbot-group 和 waylay，别碰别的服务。
回答要短，手机上一眼能看完；引用日志时只贴关键几行。`;

function bailianKey() {
  if (process.env.BAILIAN_API_KEY) return process.env.BAILIAN_API_KEY;
  try {
    const m = fs.readFileSync('/bot/.env.group', 'utf8').match(/^API_KEY=(.*)$/m);
    return m ? m[1].trim() : '';
  } catch {
    return '';
  }
}

const runs = new Map();
const order = [];
const queue = [];
let seq = 0;
let active = null;

function record(task, sessionId) {
  const id = `r${++seq}`;
  const run = {
    id, task, sessionId: sessionId || null, status: 'queued',
    startedAt: Date.now(), finishedAt: null, steps: 0, tools: [],
    lastAction: '', thinking: '', text: '', error: '', exitCode: null,
    timeoutMs: DEFAULT_TIMEOUT, child: null,
  };
  runs.set(id, run);
  order.unshift(id);
  if (order.length > 60) runs.delete(order.pop());
  return run;
}

function start(run) {
  run.status = 'running';
  run.startedAt = Date.now();
  const args = ['headless', '--json', '--permission-mode', 'danger-full-access', '--approval-policy', 'never'];
  if (run.sessionId) args.push('--session-id', run.sessionId);
  args.push(`${PREAMBLE}\n\n任务：${run.task}`);
  const child = spawn(DSH, args, {
    cwd: WORKDIR,
    env: { ...process.env, DSH_HOME, BAILIAN_API_KEY: bailianKey() },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  run.child = child;
  let buf = '';
  let stderr = '';
  child.stdout.on('data', (chunk) => {
    buf += chunk.toString('utf8');
    let nl;
    while ((nl = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, nl).trim();
      buf = buf.slice(nl + 1);
      if (!line) continue;
      let evt;
      try { evt = JSON.parse(line); } catch { continue; }
      handleEvent(run, evt);
    }
  });
  child.stderr.on('data', (c) => { stderr = (stderr + c.toString('utf8')).slice(-4000); });
  const timer = setTimeout(() => stop(run, 'timeout'), run.timeoutMs);
  child.on('close', (code) => {
    clearTimeout(timer);
    if (run.status === 'running') {
      run.status = run.text ? 'done' : 'failed';
      if (!run.text && !run.error) run.error = (stderr.trim() || `dsh exited ${code}`).slice(-600);
    }
    run.exitCode = code;
    run.finishedAt = Date.now();
    run.child = null;
    active = null;
    pump();
  });
}

function handleEvent(run, evt) {
  switch (evt.type) {
    case 'session':
      if (evt.sessionId) run.sessionId = evt.sessionId;
      break;
    case 'status':
      if (evt.phase === 'step_start') run.steps = Math.max(run.steps, evt.step || 0);
      break;
    case 'thinking':
      run.thinking = (evt.text || '').slice(-300);
      break;
    case 'tool_call':
      run.tools.push(evt.tool);
      run.lastAction = `${evt.tool}: ${(evt.input?.command || evt.input?.file_path || evt.input?.path || '').toString().slice(0, 80)}`;
      break;
    case 'text':
      if (evt.text) run.text = evt.text;
      break;
    case 'final':
      run.text = evt.text || run.text;
      if (evt.sessionId) run.sessionId = evt.sessionId;
      break;
    case 'error':
      run.error = (evt.message || 'error').slice(0, 400);
      break;
    default:
      break;
  }
}

function stop(run, why) {
  if (!run || run.status !== 'running' || !run.child) return false;
  run.status = why === 'timeout' ? 'timeout' : 'stopped';
  try { run.child.kill('SIGKILL'); } catch { /* already gone */ }
  return true;
}

function pump() {
  while (!active && queue.length) {
    const next = queue.shift();
    const run = runs.get(next);
    if (!run || run.status !== 'queued') continue;
    active = run.id;
    start(run);
  }
}

function summary(run) {
  return {
    id: run.id, status: run.status, task: run.task.slice(0, 120), sessionId: run.sessionId,
    steps: run.steps, tools: run.tools.slice(-5), lastAction: run.lastAction,
    elapsedMs: (run.finishedAt || Date.now()) - run.startedAt,
  };
}

function send(res, code, obj) {
  const body = JSON.stringify(obj);
  res.writeHead(code, { 'content-type': 'application/json; charset=utf-8', 'content-length': Buffer.byteLength(body) });
  res.end(body);
}

function readBody(req) {
  return new Promise((resolve) => {
    let data = '';
    req.on('data', (c) => { data += c; if (data.length > 100000) req.destroy(); });
    req.on('end', () => { try { resolve(data ? JSON.parse(data) : {}); } catch { resolve({}); } });
  });
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://x');
  const parts = url.pathname.split('/').filter(Boolean);

  if (req.method === 'GET' && url.pathname === '/health') {
    return send(res, 200, {
      ok: true, model: MODEL, busy: active, queued: queue.length,
      runs: runs.size, key: bailianKey() ? 'present' : 'missing',
    });
  }

  if (req.method === 'POST' && url.pathname === '/run') {
    const body = await readBody(req);
    const task = String(body.task || '').trim();
    if (!task) return send(res, 400, { error: 'task required' });
    const run = record(task, body.sessionId ? String(body.sessionId) : null);
    run.timeoutMs = Number(body.timeoutMs || DEFAULT_TIMEOUT);
    queue.push(run.id);
    pump();
    return send(res, 200, { id: run.id, status: runs.get(run.id).status, queued: queue.length });
  }

  if (req.method === 'GET' && parts[0] === 'runs') {
    const limit = Math.min(Number(url.searchParams.get('limit') || 10), 50);
    return send(res, 200, { runs: order.slice(0, limit).map((id) => summary(runs.get(id))) });
  }

  if (parts[0] === 'run' && parts[1]) {
    const run = runs.get(parts[1]);
    if (!run) return send(res, 404, { error: 'no such run' });
    if (req.method === 'GET') {
      return send(res, 200, { ...summary(run), text: run.text, error: run.error, exitCode: run.exitCode, thinking: run.thinking });
    }
    if (req.method === 'POST' && parts[2] === 'stop') {
      return send(res, 200, { id: run.id, stopped: stop(run, 'user') });
    }
  }

  send(res, 404, { error: 'not found' });
});

server.listen(PORT, HOST, () => {
  console.log(`[agent] listening on ${HOST}:${PORT} model=${MODEL} workdir=${WORKDIR}`);
});
