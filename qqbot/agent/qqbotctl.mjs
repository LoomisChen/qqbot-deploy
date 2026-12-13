#!/usr/local/bin/node
// Minimal Docker CLI for the cloud agent: talks to the daemon socket directly,
// so the image needs no docker binary and no network install.
//   qqbotctl ps
//   qqbotctl logs qqbot-group 80
//   qqbotctl restart qqbot-group
//   qqbotctl exec qqbot-group -- python -c "print(1)"
// Only the QQ-bot stack is reachable by default; pass --any to widen it.
import http from 'node:http';

const SOCK = process.env.DOCKER_SOCK || '/var/run/docker.sock';
const ALLOWED = /^(qqbot|waylay|dsh-agent)/;
const args = process.argv.slice(2);
const any = args.includes('--any');
const argv = args.filter((a) => a !== '--any');
const cmd = argv.shift();

function call(method, path, body) {
  return new Promise((resolve, reject) => {
    const req = http.request(
      { socketPath: SOCK, path, method, headers: body ? { 'content-type': 'application/json' } : {} },
      (res) => {
        const chunks = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => resolve({ status: res.statusCode, raw: Buffer.concat(chunks) }));
      },
    );
    req.on('error', reject);
    if (body) req.write(JSON.stringify(body));
    req.end();
  });
}

async function json(method, path, body) {
  const res = await call(method, path, body);
  const text = res.raw.toString('utf8');
  if (res.status >= 400) throw new Error(`docker ${res.status}: ${text.slice(0, 400)}`);
  return text ? JSON.parse(text) : {};
}

// Docker multiplexes stdout/stderr with 8-byte frame headers unless the
// container has a TTY. Decode both shapes.
function demux(buf) {
  const out = [];
  let i = 0;
  while (i + 8 <= buf.length) {
    const type = buf[i];
    const size = buf.readUInt32BE(i + 4);
    if ((type !== 0 && type !== 1 && type !== 2) || i + 8 + size > buf.length) {
      out.push(buf.slice(i).toString('utf8'));
      return out.join('');
    }
    out.push(buf.slice(i + 8, i + 8 + size).toString('utf8'));
    i += 8 + size;
  }
  if (i < buf.length) out.push(buf.slice(i).toString('utf8'));
  return out.join('');
}

async function resolve(name) {
  if (!any && !ALLOWED.test(name)) {
    throw new Error(`refused: "${name}" is outside the QQ-bot stack (pass --any to override)`);
  }
  const list = await json('GET', '/containers/json?all=1');
  const hit = list.find(
    (c) => (c.Names || []).some((n) => n.replace(/^\//, '') === name) || c.Id.startsWith(name),
  );
  if (!hit) throw new Error(`no such container: ${name}`);
  return hit;
}

const short = (s) => s.replace(/^\//, '');

async function main() {
  switch (cmd) {
    case 'ps': {
      const list = await json('GET', '/containers/json?all=1');
      const rows = list.map((c) => `${short(c.Names?.[0] || c.Id)}  ${c.State.padEnd(8)}  ${c.Image}  ${c.Status}`);
      console.log(rows.join('\n') || '(no containers)');
      break;
    }
    case 'logs': {
      const name = argv[0];
      const tail = argv[1] || '80';
      const c = await resolve(name);
      const res = await call('GET', `/containers/${c.Id}/logs?stdout=1&stderr=1&tail=${tail}&timestamps=1`);
      if (res.status >= 400) throw new Error(`docker ${res.status}: ${res.raw.toString().slice(0, 300)}`);
      console.log(demux(res.raw).trim());
      break;
    }
    case 'restart':
    case 'start':
    case 'stop': {
      const c = await resolve(argv[0]);
      const path = `/containers/${c.Id}/${cmd}` + (cmd === 'restart' ? '?t=10' : '');
      await call('POST', path);
      console.log(`${cmd}ed ${short(c.Names?.[0] || c.Id)}`);
      break;
    }
    case 'stats': {
      const c = await resolve(argv[0]);
      const s = await json('GET', `/containers/${c.Id}/stats?stream=false`);
      const mem = s.memory_stats?.usage ? (s.memory_stats.usage / 1048576).toFixed(1) : '?';
      console.log(`cpu=${s.cpu_stats ? 'n/a' : 'n/a'} mem=${mem}MiB`);
      break;
    }
    case 'exec': {
      const name = argv.shift();
      const dd = argv.indexOf('--');
      const command = dd >= 0 ? argv.slice(dd + 1) : argv;
      if (!command.length) throw new Error('usage: qqbotctl exec <name> -- <cmd> [args...]');
      const c = await resolve(name);
      const created = await json('POST', `/containers/${c.Id}/exec`, {
        AttachStdout: true, AttachStderr: true, Cmd: command,
      });
      const res = await call('POST', `/exec/${created.Id}/start`, { Detach: false, Tty: false });
      if (res.status >= 400) throw new Error(`docker ${res.status}: ${res.raw.toString().slice(0, 300)}`);
      console.log(demux(res.raw).trim());
      break;
    }
    case 'inspect': {
      const c = await resolve(argv[0]);
      const info = await json('GET', `/containers/${c.Id}/json`);
      console.log(JSON.stringify({
        name: short(info.Name), image: info.Config.Image, running: info.State.Running,
        startedAt: info.State.StartedAt, exitCode: info.State.ExitCode,
        env: (info.Config.Env || []).filter((e) => !/KEY|TOKEN|SECRET/i.test(e)),
        mounts: (info.Mounts || []).map((m) => `${m.Source} -> ${m.Destination}`),
      }, null, 2));
      break;
    }
    default:
      console.log('usage: qqbotctl ps | logs <name> [tail] | restart|start|stop <name> | exec <name> -- <cmd> | inspect <name>');
      process.exit(cmd ? 2 : 0);
  }
}

main().catch((err) => {
  console.error(`qqbotctl: ${err.message}`);
  process.exit(1);
});
