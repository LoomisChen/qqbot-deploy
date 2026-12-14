#!/bin/sh
# Add a generic service-call action to waylay so we can drive NTQQ from the bot.
set -e
mkdir -p /opt/waylay-patch
docker cp waylay:/app/qq-bridge/src/onebot/actions.js /opt/waylay-patch/actions.js.orig
python3 - <<'PY'
src = open('/opt/waylay-patch/actions.js.orig', encoding='utf-8').read()
if 'handlers.__call' in src:
    print('already patched')
else:
    patch = r'''
// --- cloud-agent patch: generic NTQQ call + join-group-by-card ---
handlers.__call = async (params, bridge) => {
  if (!bridge.session) throw new Error("no session");
  const service = String((params && params.service) || "");
  const method = String((params && params.method) || "");
  const accessor = `get${service}`;
  if (typeof bridge.session[accessor] !== "function") throw new Error(`no service ${service}`);
  const svc = bridge.session[accessor]();
  if (!svc || typeof svc[method] !== "function") throw new Error(`no method ${method}`);
  const arg = params.arg;
  const args = Array.isArray(params.args) ? params.args : null;
  const out = args ? await svc[method](...args)
                   : await svc[method](...(arg === undefined ? [] : [arg]));
  return out === undefined ? null : out;
};

handlers.join_group_card = async (params, bridge) => {
  if (!bridge.session) throw new Error("no session");
  const gs = bridge.session.getGroupService();
  const groupCode = String((params && (params.group_code || params.group_id)) || "");
  const msgSeq = String((params && params.msg_seq) || "");
  const attempts = [];
  const tryCall = async (name, args) => {
    if (typeof gs[name] !== "function") {
      attempts.push({ name, skipped: true });
      return false;
    }
    try {
      const out = await gs[name](...args);
      attempts.push({ name, grep: args.map((a) => typeof a), out: out === undefined ? null : out });
      return true;
    } catch (e) {
      attempts.push({ name, error: e.message });
      return false;
    }
  };
  // most likely shapes on this NTQQ build
  for (const args of [
    [{ groupCode, msgSeq }],
    [groupCode, msgSeq],
    [groupCode, msgSeq, ""],
  ]) {
    await tryCall("joinGroup", args);
    await new Promise((r) => setTimeout(r, 500));
  }
  return { groupCode, msgSeq, attempts };
};

'''
    marker = 'module.exports = { handlers };'
    assert marker in src, 'export marker missing'
    src = src.replace(marker, patch + marker)
    open('/opt/waylay-patch/actions.js.patched', 'w', encoding='utf-8').write(src)
    print('patched bytes:', len(src))
PY
docker cp /opt/waylay-patch/actions.js.patched waylay:/app/qq-bridge/src/onebot/actions.js
docker exec waylay sh -lc 'chown node:node /app/qq-bridge/src/onebot/actions.js; ls -l /app/qq-bridge/src/onebot/actions.js'
docker restart waylay >/dev/null
echo 'restarting waylay...'
sleep 30
docker logs --tail 12 waylay 2>&1 | tail -12
docker ps --format '{{.Names}} {{.Status}}' | head -4
