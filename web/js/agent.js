/* Profiles panel bootstrap (the old right-side side-agent chat UI was replaced by the live window dock). */
(function init() {
  $("searchShortcut").textContent = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘ K" : "Ctrl K";
  setView(state.view);
  fillSelects();
  renderList();
  openDashboardRoute();
  if (location.hostname !== "panel.test" && window.innerWidth >= 1220 && localStorage.getItem("moltskin.agentClosed") !== "1") {
    toggleSideAgent(true, { boot: true });
  }
  Promise.all([
    refresh({ silent: true }).catch(() => {}),
    loadAgentConfig().catch(() => {}),
    location.hostname !== "panel.test" ? probeSystemNetworkSilently().catch(() => {}) : Promise.resolve(),
  ]);
  setInterval(() => {
    if (document.hidden) return;
    const edited = state.editingId;
    if (edited && $("profileMask").classList.contains("show") && $("fEngine").value === "chromium") {
      api(`/profiles/${edited}/status`).then((p) => updateEditLock(edited, p.status)).catch(() => {});
    } else if (canAutoRefresh()) {
      pollDashboard().catch(() => {});
    }
  }, 4000);
  if (location.hostname !== "panel.test") {
    setInterval(() => {
      if (!document.hidden && canAutoRefresh() && state.directIpProbeEnabled !== false) {
        probeSystemNetworkSilently().catch(() => {});
      }
    }, 300000);
  }
})();
