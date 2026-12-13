#!/bin/sh
# Drive one real task through the agent HTTP API and print progress.
docker run --rm --network host node:24-slim node -e '
const post = (p, b) => fetch("http://127.0.0.1:7788" + p, {
  method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(b),
}).then((r) => r.json());
const get = (p) => fetch("http://127.0.0.1:7788" + p).then((r) => r.json());

(async () => {
  const started = await post("/run", {
    task: "用 qqbotctl 看 qqbot-group 最近 8 行日志，用一句话总结它在干什么",
  });
  console.log("started", JSON.stringify(started));
  for (let i = 0; i < 60; i++) {
    await new Promise((s) => setTimeout(s, 3000));
    const d = await get("/run/" + started.id);
    console.log(d.status, "steps=" + d.steps, d.lastAction || "", "|", (d.text || "").slice(0, 100));
    if (["done", "failed", "stopped", "timeout"].includes(d.status)) {
      console.log("FINAL:", (d.text || "").slice(0, 600));
      console.log("ERROR:", d.error || "-");
      break;
    }
  }
})();
'
