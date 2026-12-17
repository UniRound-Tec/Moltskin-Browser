/* Right-side live window dock: toggle, width resize, keyboard shortcut & settings provider forms. */
async function loadAgentConfig() {
  syncProviderFormScope("settings", agentState.provider, agentState.model);
  try {
    const cfg = await api("/agent/config");
    applyAgentConfigPayload(cfg);
  } catch (_) { /* ignore on offline */ }
}

function toggleSideAgent(forceOpen, opts = {}) {
  const next = typeof forceOpen === "boolean" ? forceOpen : !agentState.open;
  agentState.open = next;
  if (opts.userInitiated && location.hostname !== "panel.test") {
    try { localStorage.setItem("moltskin.agentClosed", next ? "0" : "1"); } catch (_) {}
  }
  $("agentDock")?.classList.toggle("open", next);
  document.querySelectorAll(".agent-trigger").forEach((btn) => {
    btn.classList.toggle("active", next);
    btn.setAttribute("aria-pressed", String(next));
  });
  if ($("agentEdgeHandle")) $("agentEdgeHandle").hidden = next;
  if (next) {
    agentState.monitorHiddenByUser = false;
    syncRunningWindowsToMonitor();
    renderAgentMonitor();
  } else {
    // Collapse: keep frames (last preview stays visible) but stop passive streams until reopened.
    for (const pid of [...agentMonitorStreams.keys()]) {
      if (!isProfileAiActing(pid)) teardownMonitorStream(pid);
    }
  }
}

document.addEventListener("click", (e) => {
  if (e.target.closest(".agent-trigger")) {
    toggleSideAgent(undefined, { userInitiated: true });
  }
});
if ($("helpCopyMcpBtn")) $("helpCopyMcpBtn").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("helpMcpCmd").textContent.trim());
    toast("已复制 MCP 启动命令");
  } catch (_) { toast("请手动选中命令复制", true); }
};
if ($("agentEdgeHandle")) $("agentEdgeHandle").onclick = () => toggleSideAgent(true, { userInitiated: true });
if ($("agentCollapseBtn")) $("agentCollapseBtn").onclick = () => toggleSideAgent(false, { userInitiated: true });
if ($("agentWideBtn")) $("agentWideBtn").onclick = () => {
  agentState.wide = !agentState.wide;
  $("agentDock")?.classList.toggle("wide", agentState.wide);
  $("agentWideBtn")?.classList.toggle("active", agentState.wide);
  if (agentState.wide && agentState.windowFrames.size > 1) {
    agentState.monitorGrid = true;
    renderAgentMonitor();
  }
};
if ($("agentHideMonitorBtn")) $("agentHideMonitorBtn").onclick = () => {
  agentState.monitorHiddenByUser = true;
  for (const pid of [...agentMonitorStreams.keys()]) teardownMonitorStream(pid);
  agentState.windowFrames.clear();
  agentState.activeMonitorPid = "";
  agentState.monitorGrid = false;
  if ($("agentMonitorTabs")) $("agentMonitorTabs").dataset.sig = "";
  if ($("agentMonitorGrid")) $("agentMonitorGrid").dataset.sig = "";
  renderAgentMonitor();
};
if ($("agentMonitorSingleStage")) {
  $("agentMonitorSingleStage").title = "点击在嵌入大屏实时操控（可直接点击、输入、扫码）";
  $("agentMonitorSingleStage").onclick = () => {
    const pid = agentState.activeMonitorPid;
    if (pid && pid !== "default") openLiveViewport(pid);
  };
}

// Drag / double-click / keyboard resize for the right dock
if ($("agentResizeGrip")) {
  $("agentResizeGrip").addEventListener("mousedown", (e) => {
    e.preventDefault();
    agentState.wide = false;
    $("agentDock")?.classList.remove("wide");
    $("agentWideBtn")?.classList.remove("active");
    document.body.style.userSelect = "none";
    const onMove = (ev) => {
      const isRtl = document.documentElement.dir === "rtl";
      const w = Math.max(360, Math.min(720, isRtl ? ev.clientX : window.innerWidth - ev.clientX));
      document.documentElement.style.setProperty("--agent-w", w + "px");
    };
    const onUp = () => {
      document.body.style.userSelect = "";
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  });
  $("agentResizeGrip").addEventListener("dblclick", () => {
    agentState.wide = false;
    $("agentDock")?.classList.remove("wide");
    $("agentWideBtn")?.classList.remove("active");
    document.documentElement.style.setProperty("--agent-w", "440px");
  });
  $("agentResizeGrip").addEventListener("keydown", (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    agentState.wide = false;
    $("agentDock")?.classList.remove("wide");
    $("agentWideBtn")?.classList.remove("active");
    const cur = $("agentDock")?.getBoundingClientRect().width || 440;
    const isRtl = document.documentElement.dir === "rtl";
    const grow = isRtl ? e.key === "ArrowRight" : e.key === "ArrowLeft";
    const next = Math.max(360, Math.min(720, cur + (grow ? 24 : -24)));
    document.documentElement.style.setProperty("--agent-w", Math.round(next) + "px");
  });
}

document.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "j") {
    e.preventDefault();
    toggleSideAgent();
  }
});

/* ---------------- Settings: built-in AI provider configuration (backend retained) ---------------- */
function bindProviderFormEvents(scope) {
  const isSettings = scope === "settings";
  const provSel = $(isSettings ? "sAgentProvider" : "agentQuickProvider");
  const modSel = $(isSettings ? "sDeepseekModel" : "agentQuickModel");
  const customWrap = $(isSettings ? "sAgentCustomModelWrap" : "agentQuickCustomModelWrap");
  const customInput = $(isSettings ? "sAgentCustomModel" : "agentQuickCustomModel");
  if (provSel) {
    provSel.onchange = () => {
      syncProviderFormScope(scope, provSel.value);
    };
  }
  if (modSel) {
    modSel.onchange = () => {
      const provObj = findAgentProvider(provSel?.value);
      const hasFetched = Number(provObj?.fetched_count || 0) > 0;
      const showCustom = (provSel?.value === "custom" && !hasFetched) || modSel.value === "__custom__";
      if (customWrap) customWrap.hidden = !showCustom;
      if (showCustom && customInput) customInput.focus();
    };
  }
}
if ($("sAgentProvider")) bindProviderFormEvents("settings");

function collectAgentFormPayload(scope) {
  const isSettings = scope === "settings";
  const prov = $(isSettings ? "sAgentProvider" : "agentQuickProvider")?.value || agentState.provider;
  const modVal = $(isSettings ? "sDeepseekModel" : "agentQuickModel")?.value || "";
  const customMod = ($(isSettings ? "sAgentCustomModel" : "agentQuickCustomModel")?.value || "").trim();
  const useCustom = modVal === "__custom__" || (prov === "custom" && Boolean(customMod));
  const finalModel = useCustom ? customMod : modVal;
  if (!finalModel) {
    throw new Error("请填写自定义模型名称（Model ID）");
  }
  const baseUrl = ($(isSettings ? "sAgentBaseUrl" : "agentQuickBaseUrl")?.value || "").trim();
  const keyInput = $(isSettings ? "sDeepseekKey" : "agentQuickKey");
  const rawKey = (keyInput?.value || "").trim();
  const modeVal = isSettings ? ($("sAgentDefaultMode")?.value || agentState.mode) : agentState.mode;
  return { prov, finalModel, baseUrl, rawKey, keyInput, modeVal };
}

async function saveAgentProviderFrom(scope) {
  const hintEl = $(scope === "settings" ? "sAgentTestResult" : "agentQuickHintText");
  try {
    const { prov, finalModel, baseUrl, rawKey, keyInput, modeVal } = collectAgentFormPayload(scope);
    const cfg = await api("/agent/config", {
      method: "PUT",
      body: JSON.stringify({
        provider: prov,
        base_url: baseUrl,
        api_key: rawKey || undefined,
        model: finalModel,
        mode: modeVal,
      }),
    });
    if (keyInput) keyInput.value = "";
    applyAgentConfigPayload(cfg);
    const msg = `✓ 已切换到 ${cfg.provider_name} · ${cfg.model_label || cfg.model}${cfg.masked_key ? " · " + cfg.masked_key : ""}`;
    if (hintEl) hintEl.textContent = msg;
    toast(`${cfg.provider_name} 接口配置已保存`);
  } catch (err) {
    if (hintEl) hintEl.textContent = `✗ ${err.message}`;
    toast(err.message, true);
  }
}

async function testAgentProviderFrom(scope, btn) {
  const hintEl = $(scope === "settings" ? "sAgentTestResult" : "agentQuickHintText");
  const labelNode = btn.querySelector("span") || btn;
  btn.disabled = true;
  const orig = labelNode.textContent;
  labelNode.textContent = "测试中…";
  try {
    const { prov, finalModel, baseUrl, rawKey } = collectAgentFormPayload(scope);
    const res = await api("/agent/test", {
      method: "POST",
      body: JSON.stringify({
        provider: prov,
        base_url: baseUrl,
        api_key: rawKey,
        model: finalModel,
      }),
    });
    const msg = `✓ ${res.provider_name || prov} 接口连通（${res.model} · ${res.latency_ms}ms）`;
    if (hintEl) hintEl.textContent = msg;
    toast(msg);
  } catch (err) {
    if (hintEl) hintEl.textContent = `✗ ${err.message}`;
    toast(err.message, true);
  } finally {
    btn.disabled = false;
    labelNode.textContent = orig;
  }
}

async function fetchAgentModelsFrom(scope, btn) {
  const isSettings = scope === "settings";
  const hintEl = $(isSettings ? "sAgentTestResult" : "agentQuickHintText");
  const prov = $(isSettings ? "sAgentProvider" : "agentQuickProvider")?.value || agentState.provider;
  const baseUrl = ($(isSettings ? "sAgentBaseUrl" : "agentQuickBaseUrl")?.value || "").trim();
  const keyInput = $(isSettings ? "sDeepseekKey" : "agentQuickKey");
  const rawKey = (keyInput?.value || "").trim();
  const labelNode = btn.querySelector("span") || btn;
  btn.disabled = true;
  const orig = labelNode.textContent;
  labelNode.textContent = "获取中…";
  try {
    const res = await api("/agent/fetch-models", {
      method: "POST",
      body: JSON.stringify({
        provider: prov,
        base_url: baseUrl,
        api_key: rawKey,
      }),
    });
    if (keyInput && rawKey) keyInput.value = "";
    if (res.config && Array.isArray(res.config.providers)) {
      agentState.providers = res.config.providers;
    }
    const picked = $(isSettings ? "sDeepseekModel" : "agentQuickModel")?.value;
    const fetchedIds = new Set((res.models || []).map((m) => m.id));
    const preferMod = (picked && fetchedIds.has(picked)) ? picked : (res.models?.[0]?.id || "");
    syncProviderFormScope(scope, prov, preferMod);
    const otherScope = isSettings ? "quick" : "settings";
    const otherProv = $(otherScope === "settings" ? "sAgentProvider" : "agentQuickProvider")?.value;
    if (otherProv === prov) {
      syncProviderFormScope(otherScope, prov, preferMod);
    }
    syncAgentModeUI();
    const msg = `✓ 已从接口获取 ${res.count} 个可用模型`;
    if (hintEl) hintEl.textContent = msg;
    toast(msg);
  } catch (err) {
    if (hintEl) hintEl.textContent = `✗ ${err.message}`;
    toast(err.message, true);
  } finally {
    btn.disabled = false;
    labelNode.textContent = orig;
  }
}

if ($("sSaveDeepseekBtn")) $("sSaveDeepseekBtn").onclick = () => saveAgentProviderFrom("settings");
if ($("sTestDeepseekBtn")) $("sTestDeepseekBtn").onclick = (e) => testAgentProviderFrom("settings", e.currentTarget);
if ($("sFetchModelsBtn")) $("sFetchModelsBtn").onclick = (e) => fetchAgentModelsFrom("settings", e.currentTarget);
