"""Workspace boundaries and cross-process locks shared by all MCP instances."""

from contextlib import ExitStack, contextmanager
import hashlib
import os
from pathlib import Path
import tempfile

from filelock import FileLock, Timeout


def workspace_path() -> Path | None:
    value = os.environ.get("ASEPRITE_MCP_WORKSPACE", "").strip()
    return Path(value).expanduser().resolve() if value else None


def checked_path(value: str) -> Path:
    root = workspace_path()
    path = Path(value).expanduser()
    if root and not path.is_absolute():
        path = root / path
    path = path.resolve()
    if root and not path.is_relative_to(root):
        raise PermissionError(f"Path must be inside the configured workspace: {root}")
    return path


@contextmanager
def lock_paths(paths: list[Path], timeout: float = 60):
    # One OS-backed lock per canonical file, including across old/new server processes.
    directory = Path(tempfile.gettempdir()) / "aseprite-mcp-locks"
    directory.mkdir(exist_ok=True)
    keys = sorted({os.path.normcase(str(path.resolve())) for path in paths})
    with ExitStack() as stack:
        for key in keys:
            digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
            try:
                stack.enter_context(FileLock(directory / f"{digest}.lock", timeout=timeout))
            except Timeout as exc:
                raise TimeoutError("Another MCP operation is still using this sprite; retry later.") from exc
        yield
