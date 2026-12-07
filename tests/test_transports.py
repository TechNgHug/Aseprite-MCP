"""Real stdio + authenticated Streamable HTTP workflows against ASEPRITE_PATH."""

import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time

import httpx2 as httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
from PIL import Image
import pytest

from aseprite_runner import AsepriteNotFoundError, resolve_aseprite_path, run_lua_template

ROOT = Path(__file__).resolve().parents[1]


@asynccontextmanager
async def connection(transport, workspace):
    env = {**os.environ, 'ASEPRITE_MCP_WORKSPACE':str(workspace)}
    args = [str(ROOT/'mcp_cli.py')]
    profiles = json.loads((ROOT/'config'/'aseprite-profiles.json').read_text())
    for name, path in profiles.items():
        if Path(path).resolve() == resolve_aseprite_path().resolve():
            args += ['--profile', name]
            break
    if transport == 'stdio':
        params = StdioServerParameters(command=sys.executable, args=args, env=env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                yield session
    else:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        env['ASEPRITE_MCP_TOKEN'] = secrets.token_urlsafe(32)
        url = f'http://127.0.0.1:{port}/mcp'
        with (workspace/'http.log').open('w', encoding='utf-8') as log:
            studio = transport == 'studio'
            studio_args = ['--studio'] if studio else []
            process = subprocess.Popen([sys.executable, *args, '--transport', 'streamable-http', '--port',str(port), *studio_args], env=env, stdout=log, stderr=log)
            try:
                async with httpx.AsyncClient() as client:
                    deadline = time.monotonic() + 15
                    while True:
                        assert process.poll() is None, (workspace/'http.log').read_text()
                        try:
                            response = await client.get(url, timeout=1)
                            assert response.status_code == 401
                            if studio:
                                page = await client.get(url.removesuffix('/mcp') + '/studio')
                                assert page.status_code == 200
                                assert '<title>Aseprite Studio' in page.text
                                assert "connect-src 'self'" in page.headers['content-security-policy']
                            break
                        except (httpx.ConnectError, httpx.TimeoutException):
                            if time.monotonic() > deadline:
                                raise TimeoutError('HTTP server startup timed out')
                            await asyncio.sleep(0.1)
                async with httpx.AsyncClient(headers={'Authorization':'Bearer '+env['ASEPRITE_MCP_TOKEN']}) as client:
                    rejected = await client.get(url, headers={'Host':'untrusted.example'})
                    assert rejected.status_code == (400 if studio else 421)
                    async with streamable_http_client(url, http_client=client) as (read, write):
                        async with ClientSession(read, write) as session:
                            yield session
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


@pytest.mark.parametrize('transport', ['stdio', 'http', 'studio'])
def test_real_mcp_workflow(transport, tmp_path):
    try:
        exe = resolve_aseprite_path()
    except AsepriteNotFoundError:
        pytest.skip('Set ASEPRITE_PATH to test a real Aseprite installation')

    async def workflow():
        async with connection(transport, tmp_path) as session:
            initialized = await session.initialize()
            tools = (await session.list_tools()).tools
            assert len(tools) == 20
            prompts = await session.list_prompts()
            assert 'draw_sprite_workflow' in {prompt.name for prompt in prompts.prompts}
            prompt = await session.get_prompt('draw_sprite_workflow', {'subject': 'moon moth'})
            assert 'moon moth' in prompt.messages[0].content.text
            runtime = await session.call_tool('get_runtime_info', {})
            assert not runtime.is_error
            data = json.loads(runtime.content[0].text)
            assert Path(data['executable']) == exe.resolve()
            assert data['mode'] == 'saved-files-batch-cli'
            if data['profile'] in ('old', 'new'):
                assert initialized.server_info.name == 'aseprite-mcp-' + data['profile']
            created = await session.call_tool('create_sprite', {'width':16,'height':16,'color_mode':'rgba','output_path':'hero.aseprite'})
            assert not created.is_error, created.content[0].text
            assert any(item.type == 'image' for item in created.content)
            duplicate = await session.call_tool('create_sprite', {'width':8,'height':8,'color_mode':'rgba','output_path':'hero.aseprite','overwrite':False})
            assert duplicate.is_error
            assert duplicate.structured_content['error_type'] == 'FileExistsError'
            painted = await session.call_tool('draw_pixels', {'file_path':'hero.aseprite','layer_name':'Body','frame_number':1,'pixels':[{'x':3,'y':4,'hex_color':'#DC285A'}]})
            assert not painted.is_error, painted.content[0].text
            exported = await session.call_tool('export_sprite', {'file_path':'hero.aseprite','output_path':'hero.png'})
            assert not exported.is_error, exported
            duplicate_export = await session.call_tool('export_sprite', {'file_path':'hero.aseprite','output_path':'hero.png','overwrite':False})
            assert duplicate_export.is_error
            assert duplicate_export.structured_content['error_type'] == 'FileExistsError'
            with Image.open(tmp_path/'hero.png') as image:
                assert image.size == (16,16)
                assert image.convert('RGBA').getpixel((3,4)) == (220,40,90,255)
            resources = await session.list_resources()
            assert any(str(r.uri) == 'ui://aseprite/viewer.html' for r in resources.resources)
            ui = await session.read_resource('ui://aseprite/viewer.html')
            assert '<html' in ui.contents[0].text.lower()
            bad = await session.call_tool('create_sprite', {'width':0,'height':16,'color_mode':'rgba','output_path':'bad.aseprite'})
            assert bad.is_error
            escaped = await session.call_tool('get_sprite_info', {'file_path':'../escape.aseprite'})
            assert escaped.is_error
            assert json.loads(escaped.content[0].text)['error_type'] == 'PermissionError'
    asyncio.run(workflow())


def test_basic_sprite_cross_version_read(tmp_path):
    profiles = json.loads((ROOT/'config'/'aseprite-profiles.json').read_text())
    if not all(Path(path).is_file() for path in profiles.values()):
        pytest.skip('Both configured Aseprite profiles are needed for cross-version testing')
    for writer, reader in [('old','new'), ('new','old')]:
        file = str(tmp_path / f'{writer}.aseprite')
        run_lua_template('create_sprite.lua.tmpl', {'width':16,'height':16,'color_mode':'rgba','output_path':file}, aseprite_path=profiles[writer])
        result = run_lua_template('get_sprite_info.lua.tmpl', {'file_path':file}, aseprite_path=profiles[reader])
        assert result.data['width'] == result.data['height'] == 16
