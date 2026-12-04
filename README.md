# Aseprite MCP Server & Studio App

Headless **Model Context Protocol (MCP)** server for automating **Aseprite** pixel art creation, editing, palette management, sprite sheet export, and interactive inspection via an **MCP App** (`ui://aseprite/viewer.html`).

## Architecture

```text
Aseprite MCP/
├── server.py                  # 20 tools + standard image previews + MCP App resource
├── mcp_cli.py                 # Fixed-version profiles, stdio / authenticated local HTTP
├── file_access.py             # Workspace boundary + cross-process file locks
├── config/                    # Executable profiles and client connection examples
├── models.py                  # Strict Pydantic v2 input/hex validation schemas
├── aseprite_runner.py         # Cross-platform ASEPRITE_PATH resolver + safe temp .lua runner
├── lua_templates/             # Modular Lua scripts executed via `aseprite -b --script <tmp.lua>`
│   ├── common.lua
│   ├── create_sprite.lua.tmpl
│   ├── add_layer_and_cel.lua.tmpl
│   ├── draw_pixels.lua.tmpl
│   ├── draw_primitive.lua.tmpl
│   ├── apply_palette.lua.tmpl
│   ├── export_sprite.lua.tmpl
│   ├── get_sprite_info.lua.tmpl
│   ├── render_preview.lua.tmpl
│   ├── add_or_duplicate_frame.lua.tmpl
│   ├── set_frame_duration.lua.tmpl
│   ├── create_animation_tag.lua.tmpl
│   ├── shift_cel_content.lua.tmpl
│   ├── generate_tween_frames.lua.tmpl
│   ├── apply_outline.lua.tmpl
│   ├── add_drop_shadow.lua.tmpl
│   ├── generate_particle_burst.lua.tmpl
│   └── draw_motion_trail.lua.tmpl
├── ui/                        # React + Vite + @modelcontextprotocol/ext-apps single-file MCP App
│   └── dist/index.html        # Self-contained bundle served at ui://aseprite/viewer.html
├── tests/                     # Lua syntax, MCP schema/mock, and real Aseprite CLI tests
└── requirements.txt
```

## Available MCP Tools

1. `create_sprite(width, height, color_mode, output_path)` — Create a new `.aseprite` file (`rgba`, `indexed`, or `grayscale`).
2. `add_layer_and_cel(file_path, layer_name, frame_number=1)` — Create/select a layer and ensure an empty cel at the target frame.
3. `draw_pixels(file_path, layer_name, frame_number, pixels)` — Batch-draw `{x, y, hex_color}` pixels on a layer/frame.
4. `draw_primitive(file_path, layer_name, shape, coords, hex_color, fill=False, frame_number=1)` — Draw `rect`, `circle`, or `line` shapes using Aseprite's native tools.
5. `apply_palette(file_path, colors)` — Override the sprite palette with custom hex colors.
6. `export_sprite(file_path, output_path, scale=1, export_spritesheet=False)` — Export to `.png`, `.gif`, or packed sprite sheet PNG + JSON metadata with crisp nearest-neighbor scaling.
7. `get_sprite_info(file_path)` — Inspect canvas dimensions, color mode, layers, `frame_durations` (ms), `tags`, and palette colors as JSON.
8. `add_or_duplicate_frame(file_path, source_frame=None, insert_at=None)` — Insert a new empty frame or duplicate an existing frame (all layer cels).
9. `set_frame_duration(file_path, frame_durations)` — Set per-frame display durations in milliseconds.
10. `create_animation_tag(file_path, tag_name, from_frame, to_frame, ani_dir="forward")` — Tag animation segments (`Idle`, `Walk`, `Attack`) with playback direction (`forward`, `reverse`, `pingpong`).
11. `shift_cel_content(file_path, layer_name, frame_number, dx, dy, wrap=False)` — Shift cel pixels along X/Y for bobbing, recoil, or wrapping background scroll.
12. `generate_tween_frames(file_path, layer_name, start_frame, end_frame, steps, effect, target_hex_color=None)` — Auto-generate intermediate frames (`fade`, `slide`, `flash_color`).
13. `apply_outline(file_path, layer_name, frame_number=None, hex_color="#000000", connectivity="4-way", inner=False)` — Apply 4-way or 8-way outer/inner pixel outlines.
14. `add_drop_shadow(file_path, source_layer, shadow_layer="Shadow", frame_number=None, offset_x=0, offset_y=2, hex_color="#1a1a2e", opacity=128, flatten_oval=False)` — Generate silhouette or flattened-oval shadows below `source_layer`.
15. `generate_particle_burst(file_path, layer_name, start_frame, num_frames, origin_x, origin_y, particle_count, colors, preset, seed=None)` — Procedural multi-frame pixel particle bursts (`explosion`, `sparks`, `dust`, `magic_aura`).
16. `draw_motion_trail(file_path, source_layer, trail_layer="MotionTrail", frame_number=1, trail_steps=3, hex_color="#00f5d4")` — Sample prior frames into a tinted fading motion trail layer.
17. `open_sprite_viewer(file_path=None, frame_number=1)` — Open **Aseprite Studio** in the Antigravity side pane or sidebar.
18. `get_runtime_info()` — Report the fixed executable, version, profile, workspace and operating mode.

Two additional app tools (`app_inspect_sprite`, `app_paint_pixel`) support the interactive viewer: **20 tools total**. Tools return JSON/text and standard MCP PNG image content; the HTML viewer is optional and requires an MCP Apps-compatible host. App visibility metadata is a UI hint, not an authorization boundary.

## Setup

Requires Python 3.10+ and an Aseprite build with Lua scripting. This checkout is tested on Windows with Python 3.14, Aseprite 1.3.2-dev and 1.3.18.6-dev. Install dependencies:

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Two fixed Aseprite versions

`config/aseprite-profiles.json` contains the executable paths for this computer:

- `old`: `D:/aseprite_old/build/bin/aseprite.exe` (1.3.2-dev)
- `new`: `D:/aseprite/build-aseprite/bin/aseprite.exe` (1.3.18.6-dev)

Both use the same Python code. Each server process stays attached to its selected executable. There is no global version-switch tool. Edit the profile paths if you move Aseprite; `--profiles-file` selects another profile file. `--aseprite-path` overrides the selected executable. Without either option, `ASEPRITE_PATH` and automatic OS discovery remain supported.

### Claude Desktop, Gemini CLI and local MCP clients

Merge the `mcpServers` entries in **config/clients.stdio.json** into your client's existing configuration, preserving its other entries:

- Claude Desktop: `%APPDATA%/Claude/claude_desktop_config.json` on Windows (Developer / Edit Config).
- Gemini CLI: `~/.gemini/settings.json` or the project's `.gemini/settings.json`.
- Antigravity or another stdio MCP host: use its MCP server configuration screen/file.

The example uses absolute paths for this checkout and creates two connections, `aseprite-old` and `aseprite-new`. On another computer update the Python and `mcp_cli.py` paths and the workspace path. Restart/reconnect the client after merging the entries.

No provider API keys are required by this MCP server: the host application manages model access. Model families are independent of Aseprite version selection. Gemini CLI support does not imply every Gemini consumer chat surface supports arbitrary local MCP servers.

Example prompts:

- "Use aseprite-new. First call get_runtime_info, then create hero.aseprite, 32 by 32 RGBA, and export hero.png."
- "Use aseprite-old to inspect hero.aseprite and list its layers and frame durations."

The configured workspace is `D:/Aseprite MCP/artifacts`. Relative sprite paths such as `hero.aseprite` are relative to that workspace, regardless of the client's working directory. Absolute paths are accepted only inside the workspace. Copy existing sprites there before editing them.

### Authenticated Streamable HTTP

HTTP is for local MCP clients or a separately secured upstream gateway. It binds only to `127.0.0.1`, at `/mcp`, and refuses to start without a workspace and `ASEPRITE_MCP_TOKEN`. Tokens are read from the environment, never command-line arguments or logs.

In each terminal, set a private token. This command generates one without printing it:

```powershell
$env:ASEPRITE_MCP_TOKEN = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
.\start-http.ps1 -Profile old
# A separate terminal with its own token:
# .\start-http.ps1 -Profile new
```

Default endpoints:

- old: `http://127.0.0.1:8765/mcp`
- new: `http://127.0.0.1:8766/mcp`

The portable launch command is:

```powershell
& .\.venv\Scripts\python.exe mcp_cli.py --profile new --workspace ./artifacts --transport streamable-http --port 8766
```

`config/clients.http.example.json` is a Gemini CLI HTTP example. Replace the token placeholder locally with the token for each server. Keep credential-bearing copies outside version control (`*.local.json` is ignored). Clients using a different configuration schema need the same URL and `Authorization: Bearer <token>` header in their own schema. HTTP and stdio expose the same tools.

This server implements local bearer authentication, not an OAuth authorization server. Do not advertise it as a public ChatGPT/Claude OAuth connector or expose it directly to the internet. Public deployment requires a separately configured HTTPS/auth gateway and host/origin allowlist; these are deliberately not enabled by the local launcher.

### ChatGPT: Secure MCP Tunnel

The recommended path is a **private Secure MCP Tunnel targeting stdio**, one tunnel for each Aseprite version. This keeps the Windows MCP process private and uses tunnel access controls instead of exposing local HTTP.

1. Install the official `tunnel-client` for Windows and run `tunnel-client help quickstart`. Use your own authorized Platform organization / ChatGPT workspace and runtime credentials. Availability and permissions depend on your account.
2. Create/select two distinct tunnel IDs. Keep runtime keys in the environment or the client's supported secret storage, not in this repository.
3. Configure two stdio profiles. The following example prepares the old version; replace `YOUR_OLD_TUNNEL_ID` with your actual ID:

```powershell
$mcpCommand = '"D:/Aseprite MCP/.venv/Scripts/python.exe" "D:/Aseprite MCP/mcp_cli.py" --profile old --workspace "D:/Aseprite MCP/artifacts"'
tunnel-client init --sample sample_mcp_stdio_local --profile aseprite-old --tunnel-id YOUR_OLD_TUNNEL_ID --mcp-command $mcpCommand
tunnel-client doctor --profile aseprite-old --explain
tunnel-client run --profile aseprite-old
```

4. Repeat with `--profile new` inside the command, tunnel profile `aseprite-new`, and a **different** tunnel ID. Keep one runtime active per tunnel.
5. In the supported ChatGPT custom MCP/plugin settings, choose **Tunnel**, select the corresponding tunnel, review discovered tools, and add the connection. Call `get_runtime_info` to verify the chosen executable before editing sprites.

The local server and examples are implemented here. Tunnel creation, credentials and ChatGPT account connection require the account owner's setup; they are not provisioned or verified by installing this repository. Do not substitute a localhost URL into a cloud connector field.

Official references (checked 2026-12-04):

- [ChatGPT connection and testing](https://developers.openai.com/plugins/deploy/connect-chatgpt)
- [Official tunnel client](https://github.com/openai/tunnel-client)
- [Gemini CLI MCP configuration](https://geminicli.com/docs/tools/mcp-server/)
- [Local MCP / Claude Desktop configuration](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/docs/2026-07-28/develop/connect-local-servers.mdx)

## File access and concurrent clients

With `--workspace` / `ASEPRITE_MCP_WORKSPACE`, all model-supplied source/output paths are resolved and checked before use, including traversal and existing symlink/junction targets. Exported sprite-sheet JSON is constrained too. The server only edits saved files with batch Lua scripts; it does not control unsaved desktop documents.

OS-backed file locks serialize an entire edit and preview across server processes sharing the same user TEMP directory, including the old and new profiles. Operations lock source and destination paths in stable order and wait up to 60 seconds per lock. These locks coordinate MCP processes, not the Aseprite GUI or unrelated programs. Avoid manually saving the same file during an MCP edit. Treat the workspace as trusted local storage: filesystem changes by another program during a call are outside this boundary, and aliases through hard links are not a supported synchronization mechanism.

For backward compatibility, direct stdio launches without a workspace retain unrestricted local paths. Use the supplied restricted configuration for AI clients. Tool annotations distinguish reads from writes; write tools may overwrite sprite files, so work on copies of valuable originals.

## Verification

Run the full suite for each executable. Separate temporary roots make the runs repeatable; no provider credentials are required:

```powershell
New-Item -ItemType Directory -Path .test-runs -Force | Out-Null
$env:ASEPRITE_PATH = 'D:/aseprite_old/build/bin/aseprite.exe'
& .\.venv\Scripts\python.exe -m pytest -q --basetemp=.test-runs/old
$env:ASEPRITE_PATH = 'D:/aseprite/build-aseprite/bin/aseprite.exe'
& .\.venv\Scripts\python.exe -m pytest -q --basetemp=.test-runs/new
```

Tests cover Lua generation, validation/error serialization, cleanup, workspace escapes, multi-process locking, authentication and real MCP stdio/HTTP workflows (create, draw, export, inspect runtime, discover UI resource and reject invalid calls). Without a real Aseprite executable, the integration tests skip. On Windows, the path-escape test uses a directory junction if symlink privileges are unavailable. Existing CLI workflows cover animation, tweening, palette, sprite-sheet export and VFX. Consumer AI client interfaces and tunnel enrollment need separate account-level acceptance checks.

### Optional viewer rebuild

The existing `ui/dist/index.html` is a self-contained MCP Apps resource. To rebuild after UI edits:

```powershell
cd ui
npm ci
npm run build
```

Core tools and PNG previews do not depend on the host rendering this HTML resource.
"# Aseprite-MCP" 
