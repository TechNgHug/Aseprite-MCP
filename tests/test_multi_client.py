"""Workspace, authentication and process-lock regressions."""

import asyncio
import json
import multiprocessing
import os
from pathlib import Path
import subprocess
import sys
import time

import httpx2 as httpx
import pytest

from file_access import checked_path, lock_paths
from mcp_cli import BearerAuth, main
import server


def test_workspace_blocks_escape_before_any_cli_or_directory_creation(tmp_path, monkeypatch):
    root = tmp_path / 'workspace'
    root.mkdir()
    monkeypatch.setenv('ASEPRITE_MCP_WORKSPACE', str(root))
    assert checked_path('hero.aseprite') == root / 'hero.aseprite'
    for value in ('../outside.aseprite', str(tmp_path / 'outside' / 'hero.aseprite')):
        result = server.create_sprite(16, 16, 'rgba', value)
        assert result.is_error
        assert result.structured_content['error_type'] == 'PermissionError'
    assert not (tmp_path / 'outside').exists()


def test_workspace_resolves_symlink_escape(tmp_path, monkeypatch):
    root = tmp_path / 'root'
    outside = tmp_path / 'outside'
    root.mkdir()
    outside.mkdir()
    try:
        (root / 'link').symlink_to(outside, target_is_directory=True)
    except OSError:
        if os.name != 'nt':
            pytest.skip('OS does not permit symlink creation')
        # Directory junctions exercise Windows path resolution without symlink privileges.
        subprocess.run(['cmd.exe', '/c', 'mklink', '/J', str(root/'link'), str(outside)],
                       check=True, capture_output=True)
    monkeypatch.setenv('ASEPRITE_MCP_WORKSPACE', str(root))
    with pytest.raises(PermissionError):
        checked_path('link/test.aseprite')


def _increment_locked(path, count):
    path = Path(path)
    for _ in range(count):
        with lock_paths([path]):
            value = int(path.read_text())
            time.sleep(0.005)
            path.write_text(str(value + 1))


def test_lock_prevents_lost_updates_across_processes(tmp_path):
    path = tmp_path / 'counter'
    path.write_text('0')
    context = multiprocessing.get_context('spawn')
    processes = [context.Process(target=_increment_locked, args=(str(path), 8)) for _ in range(3)]
    try:
        for process in processes:
            process.start()
        for process in processes:
            process.join(20)
            assert process.exitcode == 0
        assert path.read_text() == '24'
    finally:
        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join(5)


def test_http_auth_rejects_missing_or_wrong_token():
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    async def ok(request):
        return JSONResponse({'ok': True})

    async def check():
        app = BearerAuth(Starlette(routes=[Route('/mcp', ok)]), 'test-secret')
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost') as client:
            assert (await client.get('/mcp')).status_code == 401
            assert (await client.get('/mcp', headers={'Authorization':'Bearer wrong'})).status_code == 401
            assert (await client.get('/mcp', headers={'Authorization':'Bearer test-secret'})).status_code == 200
    asyncio.run(check())


def test_http_requires_workspace_and_token(tmp_path, monkeypatch):
    monkeypatch.setenv('ASEPRITE_PATH', sys.executable)
    monkeypatch.delenv('ASEPRITE_MCP_TOKEN', raising=False)
    monkeypatch.delenv('ASEPRITE_MCP_WORKSPACE', raising=False)
    monkeypatch.setattr('mcp_cli.resolve_aseprite_path', lambda _: Path(sys.executable))
    with pytest.raises(SystemExit) as exc:
        main(argv=['--transport', 'streamable-http'])
    assert exc.value.code == 2


def test_portable_preview_has_image_without_base64_in_text():
    payload = {'ok':True, 'preview_data_url':'data:image/png;base64,aGVsbG8='}
    result = server._ok_result(payload, payload)
    assert result.content[1].type == 'image'
    assert 'preview_data_url' not in result.content[0].text
    assert result.structured_content['preview_data_url'] == payload['preview_data_url']


def test_validation_error_context_is_json_serializable():
    result = server.draw_pixels('test.aseprite', 'Body', 1, [{'x':0, 'y':0, 'hex_color':'not-a-color'}])
    assert result.is_error
    assert json.loads(result.content[0].text)['error_type'] == 'ValidationError'
