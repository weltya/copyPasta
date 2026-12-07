function start(action) {
  chrome.runtime.sendMessage({ type: "run", action });
  // On ferme le popup tout de suite : sinon il apparaîtrait sur la capture d'écran.
  window.close();
}
document.getElementById("capture").onclick = () => start("capture");
document.getElementById("last").onclick = () => start("answers");

chrome.storage.session.get("report").then(({ report }) => {
  const box = document.getElementById("report");
  if (!report) { box.textContent = "Aucune exécution pour l'instant."; return; }
  const when = new Date(report.time).toLocaleTimeString("fr-FR");
  if (report.error) {
    box.innerHTML = `<div class="ko">Erreur (${when})</div>`;
    box.append(report.error);
    return;
  }
  box.innerHTML = `<div class="q">Dernière exécution : ${when}</div>`;
  for (const r of report.results) {
    const div = document.createElement("div");
    div.className = "r";
    const cls = !r.ok ? "ko" : r.confiance === "faible" ? "low" : "ok";
    div.innerHTML = `<div class="q"></div><div class="${cls}"></div>`;
    div.children[0].textContent = `${r.n}. ${r.question}`;
    div.children[1].textContent = (r.ok ? "✔ " : "✘ ") + r.detail;
    box.append(div);
  }
});
