"""Aseprite CLI execution engine and Lua script generator."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TEMPLATES_DIR = Path(__file__).resolve().parent / "lua_templates"
DEFAULT_TIMEOUT_SECONDS = 60


class AsepriteError(RuntimeError):
    """Base error for Aseprite MCP operations."""


class AsepriteNotFoundError(AsepriteError):
    """Raised when the Aseprite executable cannot be located."""


class AsepriteExecutionError(AsepriteError):
    """Raised when Aseprite CLI exits with a non-zero status or fails to produce output."""

    def __init__(
        self,
        message: str,
        *,
        returncode: int | None = None,
        stdout: str = "",
        stderr: str = "",
        command: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.command = command or []

    def to_dict(self) -> dict[str, Any]:
        return {
            "error": str(self),
            "returncode": self.returncode,
            "stdout": self.stdout.strip(),
            "stderr": self.stderr.strip(),
            "command": self.command,
        }


def resolve_aseprite_path(explicit_path: str | None = None) -> Path:
    """Resolve the Aseprite binary path from ASEPRITE_PATH or standard OS locations."""
    env_path = explicit_path or os.environ.get("ASEPRITE_PATH", "").strip()
    if env_path:
        candidate = Path(env_path).expanduser()
        if candidate.is_file():
            return candidate
        which_hit = shutil.which(env_path)
        if which_hit:
            return Path(which_hit)
        raise AsepriteNotFoundError(
            f"ASEPRITE_PATH is set to '{env_path}', but no executable was found there. "
            "Verify ASEPRITE_PATH in your environment or mcp_config.json."
        )

    which_default = shutil.which("aseprite")
    if which_default:
        return Path(which_default)

    system = platform.system()
    candidates: list[Path] = []
    if system == "Windows":
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        candidates.extend(
            [
                Path(r"C:\Program Files\Aseprite\aseprite.exe"),
                Path(r"C:\Program Files (x86)\Aseprite\aseprite.exe"),
                Path(r"C:\Program Files (x86)\Steam\steamapps\common\Aseprite\aseprite.exe"),
                Path(r"D:\aseprite\build\bin\aseprite.exe"),
                Path(r"D:\aseprite\build-aseprite\bin\aseprite.exe"),
                Path(r"D:\aseprite_old\build\bin\aseprite.exe"),
            ]
        )
        if local_app_data:
            candidates.append(Path(local_app_data) / "Programs" / "Aseprite" / "aseprite.exe")
    elif system == "Darwin":
        candidates.extend(
            [
                Path("/Applications/Aseprite.app/Contents/MacOS/aseprite"),
                Path.home() / "Applications" / "Aseprite.app" / "Contents/MacOS/aseprite",
            ]
        )
    else:
        candidates.extend(
            [
                Path("/usr/bin/aseprite"),
                Path("/usr/local/bin/aseprite"),
                Path.home() / ".local/share/Steam/steamapps/common/Aseprite/aseprite",
            ]
        )

    for path in candidates:
        if path.is_file():
            return path

    raise AsepriteNotFoundError(
        "Aseprite executable was not found. Set the ASEPRITE_PATH environment variable "
        "to point to your Aseprite binary (e.g., C:\\Program Files\\Aseprite\\aseprite.exe, "
        "/Applications/Aseprite.app/Contents/MacOS/aseprite, or /usr/bin/aseprite)."
    )


def to_lua_literal(value: Any, _indent: int = 0) -> str:
    """Safely serialize a Python primitive/list/dict into a valid Lua literal."""
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        escaped = (
            value.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("\n", "\\n")
            .replace("\r", "\\r")
            .replace("\t", "\\t")
            .replace("\0", "\\0")
        )
        return f'"{escaped}"'
    if isinstance(value, Path):
        return to_lua_literal(str(value))
    if isinstance(value, (list, tuple)):
        if not value:
            return "{}"
        items = ", ".join(to_lua_literal(item, _indent + 1) for item in value)
        return f"{{ {items} }}"
    if isinstance(value, dict):
        if not value:
            return "{}"
        parts: list[str] = []
        for k, v in value.items():
            key_str = str(k)
            if key_str.isidentifier() and key_str not in {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "goto", "if", "in", "local", "nil", "not", "or", "repeat", "return", "then", "true", "until", "while"}:
                parts.append(f"{key_str} = {to_lua_literal(v, _indent + 1)}")
            else:
                parts.append(f"[{to_lua_literal(key_str)}] = {to_lua_literal(v, _indent + 1)}")
        return "{ " + ", ".join(parts) + " }"
    raise TypeError(f"Unsupported type for Lua serialization: {type(value).__name__}")


def render_lua_script(template_name: str, params: dict[str, Any]) -> str:
    """Build a complete Lua script by combining common.lua, params table, and a template."""
    common_path = TEMPLATES_DIR / "common.lua"
    template_path = TEMPLATES_DIR / template_name
    if not common_path.is_file():
        raise FileNotFoundError(f"Missing shared Lua helper: {common_path}")
    if not template_path.is_file():
        raise FileNotFoundError(f"Missing Lua template: {template_path}")

    common_code = common_path.read_text(encoding="utf-8")
    template_code = template_path.read_text(encoding="utf-8")

    params_lua = f"local PARAMS = {to_lua_literal(params)}\n"
    return f"-- Generated by Aseprite MCP\n{params_lua}\n{common_code}\n\n{template_code}\n"


@dataclass
class AsepriteRunResult:
    """Result returned by executing a Lua script in Aseprite headless CLI."""

    data: dict[str, Any]
    stdout: str
    stderr: str
    command: list[str]


def run_lua_template(
    template_name: str,
    params: dict[str, Any],
    *,
    aseprite_path: str | None = None,
    timeout_seconds: int | None = None,
) -> AsepriteRunResult:
    """Render a Lua template into a temporary file, execute via Aseprite CLI, and clean up.

    Always removes temporary .lua and .json result files in a finally block.
    """
    exe = resolve_aseprite_path(aseprite_path)
    timeout = timeout_seconds or int(os.environ.get("ASEPRITE_TIMEOUT", DEFAULT_TIMEOUT_SECONDS))

    lua_file_path: Path | None = None
    result_json_path: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".json",
            prefix="aseprite_mcp_res_",
            encoding="utf-8",
            delete=False,
        ) as res_tmp:
            result_json_path = Path(res_tmp.name)

        full_params = dict(params)
        full_params["result_json_path"] = str(result_json_path)

        lua_source = render_lua_script(template_name, full_params)

        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".lua",
            prefix="aseprite_mcp_",
            encoding="utf-8",
            delete=False,
        ) as lua_tmp:
            lua_tmp.write(lua_source)
            lua_file_path = Path(lua_tmp.name)

        cmd = [str(exe), "-b", "--script", str(lua_file_path)]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise AsepriteExecutionError(
                f"Aseprite CLI timed out after {timeout}s while running {template_name}.",
                returncode=None,
                stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
                stderr=(exc.stderr or "") if isinstance(exc.stderr, str) else "",
                command=cmd,
            ) from exc

        stdout = proc.stdout or ""
        stderr = proc.stderr or ""

        if proc.returncode != 0:
            raise AsepriteExecutionError(
                f"Aseprite CLI exited with code {proc.returncode} while running {template_name}.",
                returncode=proc.returncode,
                stdout=stdout,
                stderr=stderr,
                command=cmd,
            )

        raw_result = ""
        if result_json_path.is_file():
            raw_result = result_json_path.read_text(encoding="utf-8").strip()

        if not raw_result:
            # Check stdout marker fallback if result file was empty
            for line in stdout.splitlines():
                if line.startswith("__ASEPRITE_MCP_JSON__:"):
                    raw_result = line.split("__ASEPRITE_MCP_JSON__:", 1)[1].strip()
                    break

        if not raw_result:
            raise AsepriteExecutionError(
                f"Aseprite CLI exited with 0 but did not produce structured output for {template_name}.",
                returncode=proc.returncode,
                stdout=stdout,
                stderr=stderr,
                command=cmd,
            )

        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError as exc:
            raise AsepriteExecutionError(
                f"Failed to parse JSON output from Aseprite script ({template_name}): {exc}",
                returncode=proc.returncode,
                stdout=stdout,
                stderr=stderr,
                command=cmd,
            ) from exc

        if isinstance(parsed, dict) and parsed.get("ok") is False:
            raise AsepriteExecutionError(
                str(parsed.get("error", f"Aseprite script reported failure in {template_name}.")),
                returncode=proc.returncode,
                stdout=stdout,
                stderr=stderr,
                command=cmd,
            )

        return AsepriteRunResult(
            data=parsed if isinstance(parsed, dict) else {"result": parsed},
            stdout=stdout,
            stderr=stderr,
            command=cmd,
        )
    finally:
        for tmp_path in (lua_file_path, result_json_path):
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass
