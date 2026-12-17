"""MCP server per-profile binding, CLI guard, and one-click setup prompt tests."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient
import pytest

from moltskin.services.core import db, mcp_server, mcp_prompt, security


def test_mcp_cli_requires_profile_and_accepts_flag_or_env(monkeypatch, capsys):
    monkeypatch.delenv("MOLTSKIN_PROFILE_ID", raising=False)
    with pytest.raises(SystemExit) as exc:
        mcp_server.main([])
    assert exc.value.code == 2
    assert "missing required profile" in capsys.readouterr().err

    with pytest.raises(SystemExit) as exc:
        mcp_server.main(["--profile", "not-a-profile"])
    assert exc.value.code == 2
    assert "invalid profile_id" in capsys.readouterr().err

    seen: dict[str, str] = {}
    monkeypatch.setattr(mcp_server, "_apply_profile_binding", lambda pid: seen.__setitem__("profile", pid))
    monkeypatch.setattr(mcp_server.mcp, "run", lambda transport: seen.__setitem__("transport", transport))

    monkeypatch.setenv("MOLTSKIN_PROFILE_ID", "pf_env001")
    mcp_server.main([])
    assert seen == {"profile": "pf_env001", "transport": "stdio"}

    seen.clear()
    mcp_server.main(["--profile", "pf_cli002"])
    assert seen == {"profile": "pf_cli002", "transport": "stdio"}

    seen.clear()
    mcp_server.main(["-p", "pf_cli003"])
    assert seen == {"profile": "pf_cli003", "transport": "stdio"}


def test_apply_profile_binding_sets_env_and_trims_global_tools(monkeypatch):
    removed: list[str] = []
    names = ("list_profiles", "click_page", "create_profile", "batch_profiles")
    monkeypatch.setenv("MOLTSKIN_PROFILE_ID", "")
    monkeypatch.setattr(
        mcp_server.mcp._tool_manager,
        "list_tools",
        lambda: [SimpleNamespace(name=name) for name in names],
    )
    monkeypatch.setattr(mcp_server.mcp, "remove_tool", lambda name: removed.append(name))
    mcp_server._apply_profile_binding("pf_bound001")
    import os

    assert os.environ["MOLTSKIN_PROFILE_ID"] == "pf_bound001"
    assert removed == ["create_profile", "batch_profiles"]


def test_cli_mcp_subcommand_forwards_profile(monkeypatch):
    from moltskin import cli

    seen: list[list[str] | None] = []
    monkeypatch.setattr(mcp_server, "main", lambda argv=None: seen.append(argv))
    assert cli.main(["mcp", "--profile", "pf_cli004"]) == 0
    assert seen == [["--profile", "pf_cli004"]]


def test_profile_binding_auto_injects_and_rejects_other_profiles(monkeypatch):
    monkeypatch.delenv("MOLTSKIN_PROFILE_ID", raising=False)
    with pytest.raises(RuntimeError, match="PROFILE_REQUIRED"):
        mcp_server.click_page(selector="#go")

    calls: list[tuple[str, str, dict[str, Any]]] = []

    def fake_request(method: str, path: str, **kwargs: Any) -> Any:
        calls.append((method, path, kwargs))
        if path == "/profiles":
            return {"items": [{"id": "pf_bound"}, {"id": "pf_other"}]}
        if path == "/profiles/pf_bound/pages":
            return {"pages": []}
        return {"ok": True}

    monkeypatch.setattr(mcp_server, "_request", fake_request)

    mcp_server.click_page("pf_explicit", selector="#go")
    assert calls[-1][1] == "/profiles/pf_explicit/pages/click"

    monkeypatch.setenv("MOLTSKIN_PROFILE_ID", "pf_bound")
    mcp_server.click_page(selector="#go")
    assert calls[-1][1] == "/profiles/pf_bound/pages/click"
    assert mcp_server.list_pages() == []
    assert mcp_server.list_profiles() == [{"id": "pf_bound"}]
    mcp_server.set_cookies(cookies_json="[]", mode="merge")
    assert calls[-1][1] == "/profiles/pf_bound/cookies"

    with pytest.raises(RuntimeError, match="PROFILE_ACL_DENIED"):
        mcp_server.click_page(profile_id="pf_other", selector="#go")
    with pytest.raises(RuntimeError, match="PROFILE_ACL_DENIED"):
        mcp_server.create_profile("Another")
    with pytest.raises(RuntimeError, match="PROFILE_ACL_DENIED"):
        mcp_server.run_social_calendar_task("task_1")
    with pytest.raises(RuntimeError, match="PROFILE_ACL_DENIED"):
        mcp_server.schedule_social_post(title="post", profile_id="pf_other")

    mcp_server.schedule_social_post(title="post")
    assert calls[-1][2]["json"]["profile_id"] == "pf_bound"


def test_bound_profile_tool_allowlist_is_a_subset_of_registered_tools():
    registered = {tool.name for tool in mcp_server.mcp._tool_manager.list_tools()}
    kept = set(mcp_server.bound_profile_tool_names(registered))
    assert kept <= registered
    assert {"list_profiles", "launch_profile", "click_page", "snapshot_page", "list_social_calendar"} <= kept
    for removed in (
        "create_profile",
        "batch_profiles",
        "copy_cookies",
        "sync_profile_state",
        "arrange_windows",
        "broadcast_windows",
        "run_social_calendar_task",
        "stats",
    ):
        assert removed not in kept


def test_mcp_prompt_endpoint_mints_single_profile_token_and_prompt(data_dir):
    from moltskin.services.core import main

    db.init_db()
    client = TestClient(main.app)
    master = {"Authorization": f"Bearer {security.get_token()}"}

    first = client.post("/api/v1/profiles", headers=master, json={"name": "MCP Target", "engine": "chromium"})
    assert first.status_code == 201, first.text
    pid = first.json()["data"]["id"]
    other = client.post("/api/v1/profiles", headers=master, json={"name": "Other Profile", "engine": "chromium"})
    assert other.status_code == 201, other.text
    other_id = other.json()["data"]["id"]

    res = client.post(f"/api/v1/profiles/{pid}/mcp-prompt", headers=master, json={})
    assert res.status_code == 200, res.text
    payload = res.json()["data"]
    assert payload["profile_id"] == pid
    assert payload["profile_name"] == "MCP Target"
    server_name = payload["server_name"]
    assert server_name == mcp_prompt.mcp_server_name(pid)
    config = payload["mcp_config"]["mcpServers"][server_name]
    assert config["command"]
    assert config["args"][-2:] == ["--profile", pid]
    assert config["env"]["MOLTSKIN_PROFILE_ID"] == pid
    assert config["env"]["MOLTSKIN_API"] == "http://testserver"
    token = config["env"]["MOLTSKIN_TOKEN"]
    assert token.startswith("msk_")
    assert payload["token_id"] in client.get("/api/v1/auth/tokens", headers=master).text
    assert pid in payload["prompt"] and "MCP Target" in payload["prompt"]
    assert "--profile" in payload["prompt"] and token in payload["prompt"]
    assert "list_profiles()" in payload["prompt"]

    scoped = {"Authorization": f"Bearer {token}"}
    listed = client.get("/api/v1/profiles", headers=scoped)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["data"]["items"]] == [pid]
    assert client.get(f"/api/v1/profiles/{pid}", headers=scoped).status_code == 200
    denied = client.get(f"/api/v1/profiles/{other_id}", headers=scoped)
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "PROFILE_ACL_DENIED"

    # The scoped token cannot mint further tokens/prompts or perform admin-only operations.
    denied_prompt = client.post(f"/api/v1/profiles/{pid}/mcp-prompt", headers=scoped, json={})
    assert denied_prompt.status_code == 403
    assert denied_prompt.json()["error"]["code"] == "SCOPE_DENIED"
    assert client.post("/api/v1/auth/tokens", headers=scoped, json={"name": "x", "scopes": ["read-only"]}).status_code == 403

    assert client.post("/api/v1/profiles/pf_missing/mcp-prompt", headers=master, json={}).status_code == 404


def test_profile_menu_exposes_copy_mcp_prompt_action():
    js = (Path(__file__).resolve().parents[1] / "web" / "js" / "profiles-actions.js").read_text(encoding="utf-8")
    assert 'data-cmd="copy-mcp-prompt"' in js
    assert "copyProfileMcpPrompt" in js
    assert "/mcp-prompt" in js
