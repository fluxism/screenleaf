const api = globalThis.browser || chrome;
let port = null,
  running = false;
function connect() {
  if (port) return;
  port = api.runtime.connectNative("org.screenleaf.browser");
  port.onDisconnect.addListener(() => {
    void api.runtime.lastError;
    port = null;
    running = false;
  });
  port.onMessage.addListener((m) => {
    running = m.active;
  });
}
async function report() {
  if (!port) connect();
  if (!port || !running) return;
  const tabs = await api.tabs.query({ active: true });
  let windows = [];
  for (const t of tabs) {
    if (
      t.incognito ||
      t.status !== "complete" ||
      !t.title ||
      !/^https?:/.test(t.url)
    )
      continue;
    const url = new URL(t.url);
    if (url.username || url.password) continue;
    windows.push({ title: t.title, url: url.origin + url.pathname });
  }
  port?.postMessage({ windows });
}
api.tabs.onActivated.addListener(report);
api.tabs.onUpdated.addListener(report);
api.windows.onFocusChanged.addListener(report);
setInterval(report, 650);
connect();
