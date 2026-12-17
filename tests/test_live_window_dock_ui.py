"""Static regression tests for the right-side live browser window dock (Side Agent chat UI removed)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_right_dock_markup_only_contains_live_window_panel():
    dock = _read("partials/agent-dock.html")
    assert 'id="agentDock"' in dock
    assert 'id="agentLiveMonitor"' in dock
    assert 'id="agentMonitorGrid"' in dock
    assert 'id="agentMonitorEmpty"' in dock
    assert "当前没有正在运行的桌面窗口" in dock
    for removed_id in (
        "agentInput",
        "agentSendBtn",
        "agentStopBtn",
        "agentVoiceBtn",
        "agentComposeBox",
        "agentComposerBox",
        "agentWelcome",
        "agentTimeline",
        "agentThreadsBtn",
        "agentResetBtn",
        "agentModelSelect",
        "agentModeSelect",
        "agentInputModeSelect",
        "agentThreadHistory",
        "agentChatScroll",
    ):
        assert removed_id not in dock, f"Removed Side Agent UI element still present: {removed_id}"


def test_agent_chat_entries_are_removed_from_pages_but_edge_toggle_remains():
    index = _read("index.html")
    assert 'id="agentEdgeHandle"' in index
    assert "实时窗口" in index
    assert "AI 中控" not in index
    for partial in (WEB / "partials").rglob("*.html"):
        text = partial.read_text(encoding="utf-8")
        assert "agent-trigger" not in text, f"Old AI side-agent entry remains in {partial}"
        assert "helpOpenAgentBtn" not in text, f"Old help entry remains in {partial}"


def test_bootstrap_and_monitor_scripts_keep_live_dock_and_ai_overlays():
    agent_js = _read("js/agent.js")
    assert "openDashboardRoute()" in agent_js
    assert "refresh({ silent: true })" in agent_js
    assert "toggleSideAgent" in agent_js
    assert "agentInput" not in agent_js

    cards_js = _read("js/agent-cards.js")
    assert "agentInput" not in cards_js

    history_js = _read("js/agent-history.js")
    assert "function toggleSideAgent" in history_js
    assert "agentResizeGrip" in history_js
    assert "agentEdgeHandle" in history_js
    assert "agentThreadHistory" not in history_js
    assert "fetchThreadHistory" not in history_js
    # Settings provider form bindings are kept even though the right-side chat UI is gone.
    assert "bindProviderFormEvents" in history_js
    assert "saveAgentProviderFrom" in history_js

    monitor_js = _read("js/agent-monitor.js")
    assert "syncAiFluidAura" in monitor_js
    assert "isProfileAiActing" in monitor_js
    assert "_AI_BROWSER_TOOLS" in monitor_js
    # Right dock lists all running profiles, not only those touched by the built-in agent.
    sync_fn = monitor_js[monitor_js.index("function syncRunningWindowsToMonitor"): monitor_js.index("function syncAgentMonitorChrome")]
    assert '.filter((p) => p.status === "running")' in sync_fn
    assert "ensureMonitorLiveStream(p.id)" in sync_fn
    # Clicking a tile/tab in the multi-window panel opens the single-window interactive live viewport.
    render_fn = monitor_js[monitor_js.index("function renderAgentMonitor"): monitor_js.index("$(\"agentMonitorGridBtn\").onclick")]
    assert render_fn.count("openLiveViewport(pid)") >= 2
    assert "agentMonitorEmpty" in monitor_js
    assert "agentState.monitorGrid = false;\n          agentState.userChoseSingle = true;" not in monitor_js

    assert "function openLiveViewport" in _read("js/live-view.js")
    css = _read("styles/agent.css")
    assert ".agent-monitor-empty" in css
    assert ".agent-dock .agent-monitor" in css
