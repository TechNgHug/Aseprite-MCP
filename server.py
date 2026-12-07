"""Aseprite MCP Server — Headless pixel art automation + interactive MCP App UI."""

from __future__ import annotations

import base64
import io
import inspect
import json
import os
import subprocess
import tempfile
from functools import wraps
from pathlib import Path
from typing import Any

from mcp.types import CallToolResult, ImageContent, TextContent, ToolAnnotations
from PIL import Image as PILImage
from pydantic import ValidationError

try:
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # pragma: no cover - mcp < 2.0 compatibility
    from mcp.server.fastmcp import FastMCP  # type: ignore[no-redef]

from aseprite_runner import (
    AsepriteError,
    AsepriteExecutionError,
    AsepriteNotFoundError,
    resolve_aseprite_path,
    run_lua_template,
)
from file_access import checked_path, lock_paths, workspace_path
from models import (
    AddDropShadowInput,
    AddLayerAndCelInput,
    AddOrDuplicateFrameInput,
    AniDirType,
    ApplyOutlineInput,
    ApplyPaletteInput,
    ColorMode,
    ConnectivityType,
    CoordsInput,
    CreateAnimationTagInput,
    CreateSpriteInput,
    DrawMotionTrailInput,
    DrawPixelsInput,
    DrawPrimitiveInput,
    ExportSpriteInput,
    FrameDurationItem,
    GenerateParticleBurstInput,
    GenerateTweenFramesInput,
    GetSpriteInfoInput,
    ParticlePresetType,
    PixelInput,
    SetFrameDurationInput,
    ShapeType,
    ShiftCelContentInput,
    TweenEffectType,
    normalize_hex_color,
    parse_hex_color,
)

APP_URI = "ui://aseprite/viewer.html"
UI_BUNDLE_PATH = Path(__file__).resolve().parent / "ui" / "dist" / "index.html"
MAX_INLINE_PREVIEW_BYTES = 450_000

INLINE_META: dict[str, Any] = {"ui": {"resourceUri": APP_URI}}
PANE_META: dict[str, Any] = {
    "ui": {"resourceUri": APP_URI},
    "com.google.antigravity/ui": {
        "entrypoints": [
            {"type": "aux_pane", "title": "Aseprite Studio"},
            {"type": "global", "title": "Aseprite Studio"},
        ]
    },
}
APP_ONLY_META: dict[str, Any] = {"ui": {"visibility": ["app"]}}

mcp = FastMCP(
    "aseprite-mcp" + ("-" + os.environ["ASEPRITE_MCP_PROFILE"] if os.environ.get("ASEPRITE_MCP_PROFILE") else ""),
    instructions=(
        "Call get_runtime_info to identify the fixed Aseprite version and workspace. "
        "Tools edit saved files through batch CLI, not unsaved documents in the desktop app. "
        "Use workspace-relative paths when a workspace is configured. Frame numbers start at 1. "
        "Use another server connection to select a different Aseprite version."
    ),
)


def file_operation(func):
    """Apply the same path boundary and lock to an entire edit + preview operation."""
    signature = inspect.signature(func)

    @wraps(func)
    def guarded(*args, **kwargs):
        try:
            bound = signature.bind(*args, **kwargs)
            paths = []
            for name in ("file_path", "output_path"):
                if bound.arguments.get(name):
                    path = checked_path(bound.arguments[name])
                    bound.arguments[name] = str(path)
                    paths.append(path)
            if bound.arguments.get("export_spritesheet") and bound.arguments.get("output_path"):
                paths.append(checked_path(str(Path(bound.arguments["output_path"]).with_suffix(".json"))))
            with lock_paths(paths):
                if bound.arguments.get("overwrite") is False and bound.arguments.get("output_path"):
                    output = Path(bound.arguments["output_path"])
                    outputs = [output, output.with_suffix(".json")] if bound.arguments.get("export_spritesheet") else [output]
                    for target in outputs:
                        if target.exists():
                            raise FileExistsError(f"Output already exists: {target.name}. Choose a new name.")
                return func(*bound.args, **bound.kwargs)
        except Exception as exc:
            return _error_result(exc, func.__name__)

    return guarded


def _encode_png_data_url(png_path: Path) -> str | None:
    """Read a PNG file and return a base64 data URL capped below trajectory limits."""
    if not png_path.is_file():
        return None
    raw = png_path.read_bytes()
    if len(raw) > MAX_INLINE_PREVIEW_BYTES:
        with PILImage.open(io.BytesIO(raw)) as img:
            img.thumbnail((512, 512), PILImage.Resampling.NEAREST)
            buf = io.BytesIO()
            img.save(buf, format="PNG", optimize=True)
            raw = buf.getvalue()
    if len(raw) > MAX_INLINE_PREVIEW_BYTES:
        return None
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _render_preview_metadata(file_path: str, frame_number: int = 1) -> dict[str, Any]:
    """Render a temporary PNG preview and collect sprite metadata for the MCP App UI."""
    preview_tmp: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            suffix=".png",
            prefix="aseprite_mcp_preview_",
            delete=False,
        ) as tmp:
            preview_tmp = Path(tmp.name)

        res = run_lua_template(
            "render_preview.lua.tmpl",
            {
                "file_path": str(Path(file_path).resolve()),
                "frame_number": frame_number,
                "preview_png_path": str(preview_tmp),
            },
        )
        payload = dict(res.data)
        data_url = _encode_png_data_url(preview_tmp)
        if data_url:
            payload["preview_data_url"] = data_url
        return payload
    finally:
        if preview_tmp is not None:
            try:
                preview_tmp.unlink(missing_ok=True)
            except OSError:
                pass


def _ok_result(
    text_payload: dict[str, Any],
    structured_payload: dict[str, Any] | None = None,
) -> CallToolResult:
    """Build a successful CallToolResult with JSON text for the model and rich UI data."""
    # Keep base64 out of model-readable JSON; standard image content also works without MCP Apps.
    text_data = {key: value for key, value in text_payload.items() if key != "preview_data_url"}
    content: list[TextContent | ImageContent] = [TextContent(type="text", text=json.dumps(text_data, indent=2))]
    preview = (structured_payload or text_payload).get("preview_data_url")
    if preview and preview.startswith("data:image/png;base64,"):
        content.append(ImageContent(type="image", data=preview.split(",", 1)[1], mime_type="image/png"))
    return CallToolResult(
        content=content,
        structured_content=structured_payload or text_payload,
        is_error=False,
    )


def _error_result(exc: Exception, tool_name: str) -> CallToolResult:
    """Build a detailed CallToolResult error payload so an AI agent can self-correct."""
    if isinstance(exc, ValidationError):
        payload = {
            "ok": False,
            "tool": tool_name,
            "error_type": "ValidationError",
            "error": str(exc),
            "details": json.loads(exc.json()),
        }
    elif isinstance(exc, AsepriteNotFoundError):
        payload = {
            "ok": False,
            "tool": tool_name,
            "error_type": "AsepriteNotFoundError",
            "error": str(exc),
            "hint": "Set ASEPRITE_PATH in environment or mcp_config.json to your aseprite executable.",
        }
    elif isinstance(exc, AsepriteExecutionError):
        payload = {
            "ok": False,
            "tool": tool_name,
            "error_type": "AsepriteExecutionError",
            **exc.to_dict(),
        }
    elif isinstance(exc, AsepriteError):
        payload = {
            "ok": False,
            "tool": tool_name,
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
    else:
        payload = {
            "ok": False,
            "tool": tool_name,
            "error_type": type(exc).__name__,
            "error": str(exc),
        }

    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
        structured_content=payload,
        is_error=True,
    )


@mcp.tool(
    title="Identify Aseprite Runtime",
    annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False),
)
def get_runtime_info() -> CallToolResult:
    """Report the executable, version, fixed profile, workspace, and saved-file operating mode."""
    try:
        exe = resolve_aseprite_path().resolve()
        result = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=15, check=False)
        if result.returncode or not result.stdout.strip():
            raise AsepriteExecutionError("Cannot identify Aseprite version.", returncode=result.returncode,
                                        stdout=result.stdout, stderr=result.stderr)
        root = workspace_path()
        return _ok_result({
            "ok": True, "profile": os.environ.get("ASEPRITE_MCP_PROFILE", "custom"),
            "executable": str(exe), "version": result.stdout.strip(),
            "workspace": str(root) if root else None, "mode": "saved-files-batch-cli",
            "edits_unsaved_documents": False,
        })
    except Exception as exc:
        return _error_result(exc, "get_runtime_info")


@mcp.prompt(title="Draw a pixel-art sprite")
def draw_sprite_workflow(subject: str, output_path: str = "sprite.aseprite") -> str:
    """Prepare a reusable prompt for drawing a layered sprite and verifying the output."""
    return (
        f"Draw this pixel-art subject using the connected Aseprite MCP tools: {subject}.\n"
        f"Create a transparent 32×32 RGBA sprite at {json.dumps(output_path, ensure_ascii=False)} "
        "relative to the configured workspace. Call get_runtime_info first to confirm the selected version. "
        "Use create_sprite with overwrite=false, then draw a readable silhouette and details on separate layers. "
        "Use get_sprite_info to verify the result and export a PNG with overwrite=false. "
        "Report the saved paths and any tool error. If a destination already exists, use a different name."
    )


@mcp.resource(
    APP_URI,
    name="Aseprite Studio",
    title="Aseprite Studio Viewer",
    description="Interactive pixel art canvas, layer list, animation scrubber, and palette inspector.",
    mime_type="text/html;profile=mcp-app",
    meta={"ui": {"prefersBorder": False}},
)
def get_viewer_html() -> str:
    """Serve the self-contained single-file MCP App HTML bundle."""
    ui_override = os.environ.get("ASEPRITE_MCP_UI_HTML", "").strip()
    target = Path(ui_override) if ui_override else UI_BUNDLE_PATH
    if target.is_file():
        return target.read_text(encoding="utf-8")
    return (
        "<!doctype html><html><body style='font-family:system-ui;padding:16px'>"
        "<h3>Aseprite Studio UI bundle not built</h3>"
        "<p>Run <code>npm install &amp;&amp; npm run build</code> inside <code>ui/</code>.</p>"
        "</body></html>"
    )


@mcp.tool(
    title="Create Aseprite Sprite",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def create_sprite(
    width: int,
    height: int,
    color_mode: ColorMode,
    output_path: str,
    overwrite: bool = True,
) -> CallToolResult:
    """Create a .aseprite file. Set overwrite=false to protect an existing output."""
    try:
        validated = CreateSpriteInput(
            width=width,
            height=height,
            color_mode=color_mode,
            output_path=output_path,
        )
        out_path = Path(validated.output_path).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)

        res = run_lua_template(
            "create_sprite.lua.tmpl",
            {
                "width": validated.width,
                "height": validated.height,
                "color_mode": validated.color_mode,
                "output_path": str(out_path),
            },
        )
        ui_data = _render_preview_metadata(str(out_path), 1)
        ui_data["tool_name"] = "create_sprite"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "create_sprite")


@mcp.tool(
    title="Add Layer and Cel",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def add_layer_and_cel(
    file_path: str,
    layer_name: str,
    frame_number: int = 1,
) -> CallToolResult:
    """Add or select a layer and create an empty cel at the specified 1-based frame."""
    try:
        validated = AddLayerAndCelInput(
            file_path=file_path,
            layer_name=layer_name,
            frame_number=frame_number,
        )
        resolved = str(Path(validated.file_path).expanduser().resolve())
        res = run_lua_template(
            "add_layer_and_cel.lua.tmpl",
            {
                "file_path": resolved,
                "layer_name": validated.layer_name,
                "frame_number": validated.frame_number,
            },
        )
        ui_data = _render_preview_metadata(resolved, validated.frame_number)
        ui_data["tool_name"] = "add_layer_and_cel"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "add_layer_and_cel")


@mcp.tool(
    title="Draw Pixels",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def draw_pixels(
    file_path: str,
    layer_name: str,
    frame_number: int,
    pixels: list[PixelInput],
) -> CallToolResult:
    """Batch-draw pixels at (x, y) coordinates with hex colors onto a target layer and frame."""
    try:
        validated = DrawPixelsInput(
            file_path=file_path,
            layer_name=layer_name,
            frame_number=frame_number,
            pixels=pixels,
        )
        resolved = str(Path(validated.file_path).expanduser().resolve())
        serialized_pixels = [
            {
                "x": px.x,
                "y": px.y,
                "hex_color": normalize_hex_color(px.hex_color),
            }
            for px in validated.pixels
        ]
        res = run_lua_template(
            "draw_pixels.lua.tmpl",
            {
                "file_path": resolved,
                "layer_name": validated.layer_name,
                "frame_number": validated.frame_number,
                "pixels": serialized_pixels,
            },
        )
        ui_data = _render_preview_metadata(resolved, validated.frame_number)
        ui_data["tool_name"] = "draw_pixels"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "draw_pixels")


@mcp.tool(
    title="Draw Geometric Primitive",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def draw_primitive(
    file_path: str,
    layer_name: str,
    shape: ShapeType,
    coords: CoordsInput,
    hex_color: str,
    fill: bool = False,
    frame_number: int = 1,
) -> CallToolResult:
    """Draw a rect, circle, or line primitive onto a layer using Aseprite's native tools."""
    try:
        validated = DrawPrimitiveInput(
            file_path=file_path,
            layer_name=layer_name,
            shape=shape,
            coords=coords,
            hex_color=hex_color,
            fill=fill,
            frame_number=frame_number,
        )
        resolved = str(Path(validated.file_path).expanduser().resolve())
        res = run_lua_template(
            "draw_primitive.lua.tmpl",
            {
                "file_path": resolved,
                "layer_name": validated.layer_name,
                "shape": validated.shape,
                "coords": validated.coords.model_dump(),
                "hex_color": parse_hex_color(validated.hex_color)[4],
                "fill": validated.fill,
                "frame_number": validated.frame_number,
            },
        )
        ui_data = _render_preview_metadata(resolved, validated.frame_number)
        ui_data["tool_name"] = "draw_primitive"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "draw_primitive")


@mcp.tool(
    title="Apply Custom Palette",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def apply_palette(
    file_path: str,
    colors: list[str],
) -> CallToolResult:
    """Override or load a custom hex color palette on an existing .aseprite file."""
    try:
        validated = ApplyPaletteInput(file_path=file_path, colors=colors)
        resolved = str(Path(validated.file_path).expanduser().resolve())
        res = run_lua_template(
            "apply_palette.lua.tmpl",
            {
                "file_path": resolved,
                "colors": validated.colors,
            },
        )
        ui_data = _render_preview_metadata(resolved, 1)
        ui_data["tool_name"] = "apply_palette"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "apply_palette")


@mcp.tool(
    title="Export Sprite",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def export_sprite(
    file_path: str,
    output_path: str,
    scale: int = 1,
    export_spritesheet: bool = False,
    overwrite: bool = True,
) -> CallToolResult:
    """Export an .aseprite file to PNG, GIF, or a packed sprite sheet with JSON metadata."""
    try:
        validated = ExportSpriteInput(
            file_path=file_path,
            output_path=output_path,
            scale=scale,
            export_spritesheet=export_spritesheet,
        )
        src_path = Path(validated.file_path).expanduser().resolve()
        out_path = Path(validated.output_path).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        metadata_json_path = out_path.with_suffix(".json")

        res = run_lua_template(
            "export_sprite.lua.tmpl",
            {
                "file_path": str(src_path),
                "output_path": str(out_path),
                "metadata_json_path": str(metadata_json_path),
                "scale": validated.scale,
                "export_spritesheet": validated.export_spritesheet,
            },
        )
        ui_data = _render_preview_metadata(str(src_path), 1)
        ui_data["output_path"] = str(out_path)
        ui_data["tool_name"] = "export_sprite"
        if out_path.suffix.lower() == ".png":
            exported_preview = _encode_png_data_url(out_path)
            if exported_preview:
                ui_data["preview_data_url"] = exported_preview
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "export_sprite")


@mcp.tool(
    title="Get Sprite Info",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False),
)
@file_operation
def get_sprite_info(file_path: str) -> CallToolResult:
    """Inspect dimensions, layers, frame count, frame_durations, tags, and palette of an .aseprite file."""
    try:
        validated = GetSpriteInfoInput(file_path=file_path)
        resolved = str(Path(validated.file_path).expanduser().resolve())
        res = run_lua_template(
            "get_sprite_info.lua.tmpl",
            {"file_path": resolved},
        )
        ui_data = _render_preview_metadata(resolved, 1)
        ui_data["tool_name"] = "get_sprite_info"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "get_sprite_info")


@mcp.tool(
    title="Add or Duplicate Frame",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def add_or_duplicate_frame(
    file_path: str,
    source_frame: int | None = None,
    insert_at: int | None = None,
) -> CallToolResult:
    """Add an empty frame or duplicate an existing frame (all layer cels) to insert_at or end of timeline."""
    try:
        validated = AddOrDuplicateFrameInput(
            file_path=file_path,
            source_frame=source_frame,
            insert_at=insert_at,
        )
        resolved = str(Path(validated.file_path).expanduser().resolve())
        res = run_lua_template(
            "add_or_duplicate_frame.lua.tmpl",
            {
                "file_path": resolved,
                "source_frame": validated.source_frame,
                "insert_at": validated.insert_at,
            },
        )
        target_frame = int(res.data.get("frame_number") or 1)
        ui_data = _render_preview_metadata(resolved, target_frame)
        ui_data["tool_name"] = "add_or_duplicate_frame"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "add_or_duplicate_frame")


@mcp.tool(
    title="Set Frame Duration",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def set_frame_duration(
    file_path: str,
    frame_durations: list[FrameDurationItem],
) -> CallToolResult:
    """Set display duration in milliseconds for specific frames on the timeline."""
    try:
        validated = SetFrameDurationInput(
            file_path=file_path,
            frame_durations=frame_durations,
        )
        resolved = str(Path(validated.file_path).expanduser().resolve())
        res = run_lua_template(
            "set_frame_duration.lua.tmpl",
            {
                "file_path": resolved,
                "frame_durations": [item.model_dump() for item in validated.frame_durations],
            },
        )
        ui_data = _render_preview_metadata(resolved, validated.frame_durations[0].frame_number)
        ui_data["tool_name"] = "set_frame_duration"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "set_frame_duration")


@mcp.tool(
    title="Create Animation Tag",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def create_animation_tag(
    file_path: str,
    tag_name: str,
    from_frame: int,
    to_frame: int,
    ani_dir: AniDirType = "forward",
) -> CallToolResult:
    """Create a named animation tag spanning [from_frame, to_frame] with playback direction."""
    try:
        validated = CreateAnimationTagInput(
            file_path=file_path,
            tag_name=tag_name,
            from_frame=from_frame,
            to_frame=to_frame,
            ani_dir=ani_dir,
        )
        resolved = str(Path(validated.file_path).expanduser().resolve())
        res = run_lua_template(
            "create_animation_tag.lua.tmpl",
            {
                "file_path": resolved,
                "tag_name": validated.tag_name,
                "from_frame": validated.from_frame,
                "to_frame": validated.to_frame,
                "ani_dir": validated.ani_dir,
            },
        )
        ui_data = _render_preview_metadata(resolved, validated.from_frame)
        ui_data["tool_name"] = "create_animation_tag"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "create_animation_tag")


@mcp.tool(
    title="Shift Cel Content",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def shift_cel_content(
    file_path: str,
    layer_name: str,
    frame_number: int,
    dx: int,
    dy: int,
    wrap: bool = False,
) -> CallToolResult:
    """Shift pixels of a specific cel along X/Y (supports wrap=True for scrolling backgrounds)."""
    try:
        validated = ShiftCelContentInput(
            file_path=file_path,
            layer_name=layer_name,
            frame_number=frame_number,
            dx=dx,
            dy=dy,
            wrap=wrap,
        )
        resolved = str(Path(validated.file_path).expanduser().resolve())
        res = run_lua_template(
            "shift_cel_content.lua.tmpl",
            {
                "file_path": resolved,
                "layer_name": validated.layer_name,
                "frame_number": validated.frame_number,
                "dx": validated.dx,
                "dy": validated.dy,
                "wrap": validated.wrap,
            },
        )
        ui_data = _render_preview_metadata(resolved, validated.frame_number)
        ui_data["tool_name"] = "shift_cel_content"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "shift_cel_content")


@mcp.tool(
    title="Generate Tween Frames",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def generate_tween_frames(
    file_path: str,
    layer_name: str,
    start_frame: int,
    end_frame: int,
    steps: int,
    effect: TweenEffectType,
    target_hex_color: str | None = None,
) -> CallToolResult:
    """Generate intermediate tween frames between start_frame and end_frame ('fade', 'slide', or 'flash_color')."""
    try:
        validated = GenerateTweenFramesInput(
            file_path=file_path,
            layer_name=layer_name,
            start_frame=start_frame,
            end_frame=end_frame,
            steps=steps,
            effect=effect,
            target_hex_color=target_hex_color,
        )
        resolved = str(Path(validated.file_path).expanduser().resolve())
        res = run_lua_template(
            "generate_tween_frames.lua.tmpl",
            {
                "file_path": resolved,
                "layer_name": validated.layer_name,
                "start_frame": validated.start_frame,
                "end_frame": validated.end_frame,
                "steps": validated.steps,
                "effect": validated.effect,
                "target_hex_color": validated.target_hex_color,
            },
        )
        preview_frame = validated.start_frame + 1
        ui_data = _render_preview_metadata(resolved, preview_frame)
        ui_data["tool_name"] = "generate_tween_frames"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "generate_tween_frames")


@mcp.tool(
    title="Apply Pixel Outline",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def apply_outline(
    file_path: str,
    layer_name: str,
    frame_number: int | None = None,
    hex_color: str = "#000000",
    connectivity: ConnectivityType = "4-way",
    inner: bool = False,
) -> CallToolResult:
    """Add a 4-way or 8-way outer/inner pixel outline around non-transparent pixels on a layer."""
    try:
        validated = ApplyOutlineInput(
            file_path=file_path,
            layer_name=layer_name,
            frame_number=frame_number,
            hex_color=hex_color,
            connectivity=connectivity,
            inner=inner,
        )
        resolved = str(Path(validated.file_path).expanduser().resolve())
        res = run_lua_template(
            "apply_outline.lua.tmpl",
            {
                "file_path": resolved,
                "layer_name": validated.layer_name,
                "frame_number": validated.frame_number,
                "hex_color": validated.hex_color,
                "connectivity": validated.connectivity,
                "inner": validated.inner,
            },
        )
        preview_frame = validated.frame_number or 1
        ui_data = _render_preview_metadata(resolved, preview_frame)
        ui_data["tool_name"] = "apply_outline"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "apply_outline")


@mcp.tool(
    title="Add Drop Shadow",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def add_drop_shadow(
    file_path: str,
    source_layer: str,
    shadow_layer: str = "Shadow",
    frame_number: int | None = None,
    offset_x: int = 0,
    offset_y: int = 2,
    hex_color: str = "#1a1a2e",
    opacity: int = 128,
    flatten_oval: bool = False,
) -> CallToolResult:
    """Create a silhouette or flattened-oval drop shadow on a layer placed beneath source_layer."""
    try:
        validated = AddDropShadowInput(
            file_path=file_path,
            source_layer=source_layer,
            shadow_layer=shadow_layer,
            frame_number=frame_number,
            offset_x=offset_x,
            offset_y=offset_y,
            hex_color=hex_color,
            opacity=opacity,
            flatten_oval=flatten_oval,
        )
        resolved = str(Path(validated.file_path).expanduser().resolve())
        res = run_lua_template(
            "add_drop_shadow.lua.tmpl",
            {
                "file_path": resolved,
                "source_layer": validated.source_layer,
                "shadow_layer": validated.shadow_layer,
                "frame_number": validated.frame_number,
                "offset_x": validated.offset_x,
                "offset_y": validated.offset_y,
                "hex_color": validated.hex_color,
                "opacity": validated.opacity,
                "flatten_oval": validated.flatten_oval,
            },
        )
        preview_frame = validated.frame_number or 1
        ui_data = _render_preview_metadata(resolved, preview_frame)
        ui_data["tool_name"] = "add_drop_shadow"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "add_drop_shadow")


@mcp.tool(
    title="Generate Particle Burst",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def generate_particle_burst(
    file_path: str,
    layer_name: str,
    start_frame: int,
    num_frames: int,
    origin_x: int,
    origin_y: int,
    particle_count: int,
    colors: list[str],
    preset: ParticlePresetType,
    seed: int | None = None,
) -> CallToolResult:
    """Generate multi-frame pixel particle bursts ('explosion', 'sparks', 'dust', 'magic_aura')."""
    try:
        validated = GenerateParticleBurstInput(
            file_path=file_path,
            layer_name=layer_name,
            start_frame=start_frame,
            num_frames=num_frames,
            origin_x=origin_x,
            origin_y=origin_y,
            particle_count=particle_count,
            colors=colors,
            preset=preset,
            seed=seed,
        )
        resolved = str(Path(validated.file_path).expanduser().resolve())
        res = run_lua_template(
            "generate_particle_burst.lua.tmpl",
            {
                "file_path": resolved,
                "layer_name": validated.layer_name,
                "start_frame": validated.start_frame,
                "num_frames": validated.num_frames,
                "origin_x": validated.origin_x,
                "origin_y": validated.origin_y,
                "particle_count": validated.particle_count,
                "colors": validated.colors,
                "preset": validated.preset,
                "seed": validated.seed,
            },
        )
        preview_frame = validated.start_frame + (validated.num_frames // 2)
        ui_data = _render_preview_metadata(resolved, preview_frame)
        ui_data["tool_name"] = "generate_particle_burst"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "generate_particle_burst")


@mcp.tool(
    title="Draw Motion Trail",
    meta=INLINE_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def draw_motion_trail(
    file_path: str,
    source_layer: str,
    trail_layer: str = "MotionTrail",
    frame_number: int = 1,
    trail_steps: int = 3,
    hex_color: str = "#00f5d4",
) -> CallToolResult:
    """Sample preceding frames from source_layer and composite tinted fading after-images onto trail_layer."""
    try:
        validated = DrawMotionTrailInput(
            file_path=file_path,
            source_layer=source_layer,
            trail_layer=trail_layer,
            frame_number=frame_number,
            trail_steps=trail_steps,
            hex_color=hex_color,
        )
        resolved = str(Path(validated.file_path).expanduser().resolve())
        res = run_lua_template(
            "draw_motion_trail.lua.tmpl",
            {
                "file_path": resolved,
                "source_layer": validated.source_layer,
                "trail_layer": validated.trail_layer,
                "frame_number": validated.frame_number,
                "trail_steps": validated.trail_steps,
                "hex_color": validated.hex_color,
            },
        )
        ui_data = _render_preview_metadata(resolved, validated.frame_number)
        ui_data["tool_name"] = "draw_motion_trail"
        return _ok_result(res.data, ui_data)
    except Exception as exc:
        return _error_result(exc, "draw_motion_trail")


@mcp.tool(
    name="open_sprite_viewer",
    title="Aseprite Studio",
    meta=PANE_META,
    annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False),
)
@file_operation
def open_sprite_viewer(
    file_path: str | None = None,
    frame_number: int = 1,
) -> CallToolResult:
    """Open the interactive Aseprite Studio viewer in the side pane or sidebar."""
    try:
        if not file_path:
            default_payload = {
                "ok": True,
                "message": "Aseprite Studio is ready. Enter a .aseprite file path or invoke a sprite tool.",
            }
            return _ok_result(default_payload, default_payload)

        resolved = str(Path(file_path).expanduser().resolve())
        ui_data = _render_preview_metadata(resolved, max(1, frame_number))
        ui_data["tool_name"] = "open_sprite_viewer"
        return _ok_result(
            {
                "ok": True,
                "file_path": resolved,
                "width": ui_data.get("width"),
                "height": ui_data.get("height"),
                "frames_count": ui_data.get("frames_count"),
            },
            ui_data,
        )
    except Exception as exc:
        return _error_result(exc, "open_sprite_viewer")


@mcp.tool(
    name="app_inspect_sprite",
    title="Inspect Sprite Preview (App)",
    meta=APP_ONLY_META,
    annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False),
)
@file_operation
def app_inspect_sprite(file_path: str, frame_number: int = 1) -> CallToolResult:
    """App-only tool for refreshing frame previews and metadata inside Aseprite Studio."""
    try:
        validated = GetSpriteInfoInput(file_path=file_path)
        resolved = str(Path(validated.file_path).expanduser().resolve())
        ui_data = _render_preview_metadata(resolved, max(1, frame_number))
        ui_data["tool_name"] = "app_inspect_sprite"
        return _ok_result(ui_data, ui_data)
    except Exception as exc:
        return _error_result(exc, "app_inspect_sprite")


@mcp.tool(
    name="app_paint_pixel",
    title="Paint Single Pixel (App)",
    meta=APP_ONLY_META,
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@file_operation
def app_paint_pixel(
    file_path: str,
    layer_name: str,
    frame_number: int,
    x: int,
    y: int,
    hex_color: str,
) -> CallToolResult:
    """App-only tool enabling interactive canvas pixel painting from Aseprite Studio."""
    try:
        validated = DrawPixelsInput(
            file_path=file_path,
            layer_name=layer_name,
            frame_number=frame_number,
            pixels=[PixelInput(x=x, y=y, hex_color=hex_color)],
        )
        resolved = str(Path(validated.file_path).expanduser().resolve())
        run_lua_template(
            "draw_pixels.lua.tmpl",
            {
                "file_path": resolved,
                "layer_name": validated.layer_name,
                "frame_number": validated.frame_number,
                "pixels": [
                    {
                        "x": x,
                        "y": y,
                        "hex_color": normalize_hex_color(hex_color),
                    }
                ],
            },
        )
        ui_data = _render_preview_metadata(resolved, validated.frame_number)
        ui_data["tool_name"] = "app_paint_pixel"
        return _ok_result(ui_data, ui_data)
    except Exception as exc:
        return _error_result(exc, "app_paint_pixel")


if __name__ == "__main__":
    from mcp_cli import main
    main(mcp)
