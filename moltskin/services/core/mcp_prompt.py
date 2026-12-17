"""Per-profile MCP setup prompt builder and launcher command discovery."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import sys
from typing import Any

from . import config

# Scopes granted to the dedicated per-profile MCP token minted for the one-click prompt.
MCP_PROFILE_SCOPES: tuple[str, ...] = ("browser-control", "evaluate", "cookies", "vault")


def resolve_mcp_command() -> tuple[str, list[str]]:
    """Return ``(command, base_args)`` that launches the local ``moltskin-mcp`` server.

    Prefers the console-script entrypoint next to the running Python interpreter
    (``.venv/Scripts/moltskin-mcp.exe`` and POSIX equivalents), then falls back to
    ``python <mcp_server.py>`` or a PATH-resolved ``moltskin-mcp``.
    """
    exe = Path(sys.executable).resolve()
    if exe.name.lower() == "pythonw.exe":
        sibling = exe.with_name("python.exe")
        if sibling.is_file():
            exe = sibling
    names = ("moltskin-mcp.exe", "moltskin-mcp.cmd") if sys.platform == "win32" else ("moltskin-mcp",)
    for name in names:
        candidate = exe.parent / name
        if candidate.is_file():
            return str(candidate), []
    script = config.ROOT / "moltskin" / "services" / "core" / "mcp_server.py"
    if script.is_file():
        return str(exe), [str(script)]
    found = shutil.which("moltskin-mcp")
    if found:
        return found, []
    return "moltskin-mcp", []


def mcp_server_name(profile_id: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_-]+", "-", str(profile_id or "").strip()).strip("-") or "profile"
    return f"moltskin-{clean}"


def _shell_arg(value: str) -> str:
    if sys.platform == "win32":
        return '"' + value.replace('"', '\\"') + '"'
    return "'" + value.replace("'", "'\\''") + "'"


def build_mcp_prompt(
    *,
    profile_id: str,
    profile_name: str,
    api_url: str,
    token: str,
    command: str | None = None,
    base_args: list[str] | None = None,
) -> dict[str, Any]:
    """Build the copy-paste prompt and ready-made MCP client configs for one profile."""
    if command is None:
        command, discovered_args = resolve_mcp_command()
        if base_args is None:
            base_args = discovered_args
    args = [*(base_args or []), "--profile", profile_id]
    server_name = mcp_server_name(profile_id)
    clean_api = str(api_url or "http://127.0.0.1:8765").rstrip("/")
    env = {
        "MOLTSKIN_PROFILE_ID": profile_id,
        "MOLTSKIN_API": clean_api,
        "MOLTSKIN_TOKEN": token,
    }
    mcp_config: dict[str, Any] = {
        "mcpServers": {
            server_name: {
                "command": command,
                "args": args,
                "env": env,
            }
        }
    }
    claude_args = " ".join(_shell_arg(part) for part in args)
    claude_cmd = (
        f"claude mcp add {server_name} "
        f"-e MOLTSKIN_PROFILE_ID={_shell_arg(profile_id)} "
        f"-e MOLTSKIN_API={_shell_arg(clean_api)} "
        f"-e MOLTSKIN_TOKEN={_shell_arg(token)} "
        f"-- {_shell_arg(command)} {claude_args}"
    )
    toml_env = ", ".join(f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in env.items())
    toml_config = "\n".join(
        (
            f"[mcp_servers.{server_name}]",
            f"command = {json.dumps(command, ensure_ascii=False)}",
            f"args = {json.dumps(args, ensure_ascii=False)}",
            f"env = {{ {toml_env} }}",
        )
    )
    scopes_text = ", ".join(MCP_PROFILE_SCOPES)
    prompt = f"""请帮我把 Moltskin MCP 服务器接入当前 AI Agent（Claude Code / Codex / Cursor / Claude Desktop 等），并锁定到以下 Moltskin 浏览器环境：

- 环境名称：{profile_name}
- profile_id：{profile_id}
- MCP 服务器名：{server_name}

重要：这个 MCP 服务器**必须**在启动时传入 profile，只能操作 profile_id={profile_id} 这一个环境（不传 profile 时 `moltskin-mcp` 会直接报错退出）。请把下面配置写入你当前使用的 Agent 的 MCP 配置文件（或运行对应命令），不要修改 profile 参数：

通用 JSON（Claude Desktop / Cursor 等 `mcp.json`）：
```json
{json.dumps(mcp_config, ensure_ascii=False, indent=2)}
```

Claude Code 命令：
```bash
{claude_cmd}
```

Codex（`~/.codex/config.toml`）：
```toml
{toml_config}
```

说明：
1. `MOLTSKIN_TOKEN` 是为该环境单独签发的受限 Token（scopes: {scopes_text}，profile_ids 白名单仅含 {profile_id}），请不要替换成主 Token。
2. 配置好后请重载 MCP 连接，并先调用 `list_profiles()` 验证只返回该环境；需要打开浏览器时调用 `launch_profile()`。
3. 该 MCP 已绑定该环境，所有工具都会自动作用于它，`profile_id` 参数可以省略；如果传入其他 profile_id 会被拒绝，并且列表里只会暴露单环境相关工具。
4. 如需为其他环境配置，请回到 Moltskin 面板，在对应环境行的「更多操作」菜单里点击「复制 MCP 接入提示词」重新获取。
"""
    return {
        "profile_id": profile_id,
        "profile_name": profile_name,
        "server_name": server_name,
        "api_url": clean_api,
        "scopes": list(MCP_PROFILE_SCOPES),
        "mcp_config": mcp_config,
        "claude_command": claude_cmd,
        "prompt": prompt,
    }
