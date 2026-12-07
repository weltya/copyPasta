// Service worker : reçoit le raccourci (ou le clic du popup), demande les réponses à
// l'hôte natif (qcm.py), puis injecte fill.js dans l'onglet actif pour les appliquer.
const HOST = "com.qcm.host";

chrome.commands.onCommand.addListener((command, tab) => {
  run(command === "capture-fill" ? "capture" : "answers", tab);
});

chrome.runtime.onMessage.addListener((msg) => {
  if (msg?.type !== "run") return;
  chrome.tabs.query({ active: true, currentWindow: true }).then(([tab]) => run(msg.action, tab));
});

// Un port natif (connectNative) garde le service worker en vie pendant l'analyse (5-8 s),
// contrairement à un service worker inactif qui serait arrêté au bout de 30 s.
function askHost(action) {
  return new Promise((resolve, reject) => {
    const port = chrome.runtime.connectNative(HOST);
    let answered = false;
    port.onMessage.addListener((msg) => {
      answered = true;
      port.disconnect();
      msg.ok ? resolve(msg.questions) : reject(new Error(msg.error));
    });
    port.onDisconnect.addListener(() => {
      if (!answered) reject(new Error(chrome.runtime.lastError?.message || "Hôte natif déconnecté"));
    });
    port.postMessage({ action });
  });
}

async function badge(text, color) {
  await chrome.action.setBadgeText({ text });
  if (color) await chrome.action.setBadgeBackgroundColor({ color });
}

let running = false;
async function run(action, tab) {
  if (running || !tab?.id) return;
  running = true;
  await badge("…", "#666");
  let report;
  try {
    const questions = await askHost(action);
    const target = { tabId: tab.id };
    await chrome.scripting.executeScript({ target, files: ["fill.js"] });
    const [{ result }] = await chrome.scripting.executeScript({
      target, func: (qs) => window.__qcmFill(qs), args: [questions],
    });
    report = { time: Date.now(), action, results: result };
    const ok = result.filter((r) => r.ok).length;
    await badge(String(ok), ok === result.length && ok > 0 ? "#1f8a4c" : "#d98b00");
  } catch (e) {
    report = { time: Date.now(), action, error: e.message };
    await badge("!", "#c0392b");
  } finally {
    running = false;
  }
  await chrome.storage.session.set({ report });
  setTimeout(() => badge(""), 5000);
}
