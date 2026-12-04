"""Tests for MCP server schema, Pydantic validation, temp cleanup, and error handling."""

from __future__ import annotations

import asyncio
import json
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import ValidationError

import aseprite_runner
import server
from models import (
    AddDropShadowInput,
    AddLayerAndCelInput,
    AddOrDuplicateFrameInput,
    ApplyOutlineInput,
    ApplyPaletteInput,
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
    PixelInput,
    SetFrameDurationInput,
    ShiftCelContentInput,
    parse_hex_color,
)

REQUIRED_TOOLS = {
    "create_sprite",
    "add_layer_and_cel",
    "draw_pixels",
    "draw_primitive",
    "apply_palette",
    "export_sprite",
    "get_sprite_info",
    "add_or_duplicate_frame",
    "set_frame_duration",
    "create_animation_tag",
    "shift_cel_content",
    "generate_tween_frames",
    "apply_outline",
    "add_drop_shadow",
    "generate_particle_burst",
    "draw_motion_trail",
}


def test_mcp_server_registers_all_required_tools_and_valid_schemas() -> None:
    tools = asyncio.run(server.mcp.list_tools())
    tool_map = {t.name: t for t in tools}

    assert REQUIRED_TOOLS.issubset(tool_map.keys())
    assert "open_sprite_viewer" in tool_map
    assert "app_inspect_sprite" in tool_map
    assert "app_paint_pixel" in tool_map

    for name in REQUIRED_TOOLS:
        schema = tool_map[name].input_schema
        assert isinstance(schema, dict)
        assert schema.get("type") == "object"
        assert isinstance(schema.get("properties"), dict)
        dumped = json.dumps(tool_map[name].model_dump(by_alias=True, exclude_none=True))
        assert name in dumped

    assert tool_map["create_sprite"].meta == server.INLINE_META
    assert tool_map["add_or_duplicate_frame"].meta == server.INLINE_META
    assert tool_map["generate_tween_frames"].meta == server.INLINE_META
    assert tool_map["open_sprite_viewer"].meta == server.PANE_META
    assert tool_map["app_inspect_sprite"].meta == server.APP_ONLY_META


def test_mcp_server_registers_ui_resource() -> None:
    resources = asyncio.run(server.mcp.list_resources())
    res_map = {str(r.uri): r for r in resources}
    assert server.APP_URI in res_map
    assert res_map[server.APP_URI].mime_type == "text/html;profile=mcp-app"


def test_pydantic_validation_strictness() -> None:
    r, g, b, a, canonical = parse_hex_color("#3aF")
    assert (r, g, b, a, canonical) == (0x33, 0xAA, 0xFF, 0xFF, "#33AAFFFF")

    with pytest.raises(ValidationError):
        CreateSpriteInput(width=0, height=16, color_mode="rgba", output_path="a.aseprite")

    with pytest.raises(ValidationError):
        CreateSpriteInput(width=16, height=16, color_mode="cmyk", output_path="a.aseprite")  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        AddLayerAndCelInput(file_path="a.aseprite", layer_name="L1", frame_number=0)

    with pytest.raises(ValidationError):
        DrawPixelsInput(
            file_path="a.aseprite",
            layer_name="L1",
            frame_number=1,
            pixels=[PixelInput(x=1, y=1, hex_color="not-a-hex")],
        )

    with pytest.raises(ValidationError):
        DrawPrimitiveInput(
            file_path="a.aseprite",
            layer_name="L1",
            shape="triangle",  # type: ignore[arg-type]
            coords=CoordsInput(x1=0, y1=0, x2=5, y2=5),
            hex_color="#FFFFFF",
            fill=True,
        )

    with pytest.raises(ValidationError):
        ApplyPaletteInput(file_path="a.aseprite", colors=[])

    with pytest.raises(ValidationError):
        ExportSpriteInput(file_path="a.aseprite", output_path="out.png", scale=0)

    # Animation models validation
    with pytest.raises(ValidationError):
        AddOrDuplicateFrameInput(file_path="a.aseprite", source_frame=0)

    with pytest.raises(ValidationError):
        SetFrameDurationInput(
            file_path="a.aseprite",
            frame_durations=[FrameDurationItem(frame_number=1, duration_ms=0)],
        )

    with pytest.raises(ValidationError):
        CreateAnimationTagInput(
            file_path="a.aseprite",
            tag_name="Idle",
            from_frame=4,
            to_frame=2,
            ani_dir="forward",
        )

    with pytest.raises(ValidationError):
        CreateAnimationTagInput(
            file_path="a.aseprite",
            tag_name="Idle",
            from_frame=1,
            to_frame=4,
            ani_dir="zigzag",  # type: ignore[arg-type]
        )

    with pytest.raises(ValidationError):
        ShiftCelContentInput(
            file_path="a.aseprite",
            layer_name="Body",
            frame_number=0,
            dx=0,
            dy=-1,
        )

    with pytest.raises(ValidationError):
        GenerateTweenFramesInput(
            file_path="a.aseprite",
            layer_name="Body",
            start_frame=3,
            end_frame=2,
            steps=2,
            effect="fade",
        )

    with pytest.raises(ValidationError):
        GenerateTweenFramesInput(
            file_path="a.aseprite",
            layer_name="Body",
            start_frame=1,
            end_frame=2,
            steps=2,
            effect="flash_color",
            target_hex_color="bad_color",
        )

    # VFX models validation
    with pytest.raises(ValidationError):
        ApplyOutlineInput(
            file_path="a.aseprite",
            layer_name="Hero",
            connectivity="6-way",  # type: ignore[arg-type]
        )

    with pytest.raises(ValidationError):
        AddDropShadowInput(
            file_path="a.aseprite",
            source_layer="Hero",
            opacity=300,
        )

    with pytest.raises(ValidationError):
        GenerateParticleBurstInput(
            file_path="a.aseprite",
            layer_name="VFX",
            start_frame=1,
            num_frames=6,
            origin_x=16,
            origin_y=16,
            particle_count=20,
            colors=["#FFFFFF"],
            preset="fireworks",  # type: ignore[arg-type]
        )

    with pytest.raises(ValidationError):
        DrawMotionTrailInput(
            file_path="a.aseprite",
            source_layer="Hero",
            frame_number=1,
            trail_steps=0,
        )


def test_missing_aseprite_path_returns_structured_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASEPRITE_PATH", "C:/nonexistent/aseprite_missing.exe")
    result = server.create_sprite(16, 16, "rgba", "C:/tmp/test.aseprite")
    assert result.is_error is True
    payload = json.loads(result.content[0].text)
    assert payload["error_type"] == "AsepriteNotFoundError"
    assert "ASEPRITE_PATH" in payload["error"]


def test_temp_lua_files_are_cleaned_up_on_success_and_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_exe = tmp_path / "aseprite.exe"
    fake_exe.write_text("", encoding="utf-8")
    monkeypatch.setenv("ASEPRITE_PATH", str(fake_exe))

    # Observe only this test's temp files, not other MCP processes running concurrently.
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    temp_dir = tmp_path
    before_files = {p.name for p in temp_dir.glob("aseprite_mcp_*")}

    def fake_run_ok(cmd: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
        lua_path = Path(cmd[3])
        assert lua_path.is_file()
        assert lua_path.suffix == ".lua"
        content = lua_path.read_text(encoding="utf-8")
        for line in content.splitlines():
            if line.startswith("local PARAMS ="):
                marker = 'result_json_path = "'
                start = line.index(marker) + len(marker)
                end = line.index('"', start)
                res_path = Path(line[start:end].replace("\\\\", "\\"))
                res_path.write_text(json.dumps({"ok": True, "width": 16, "height": 16}), encoding="utf-8")
                break
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    with patch("aseprite_runner.subprocess.run", side_effect=fake_run_ok):
        res = aseprite_runner.run_lua_template("get_sprite_info.lua.tmpl", {"file_path": "x.aseprite"})
        assert res.data["ok"] is True

    after_ok_files = {p.name for p in temp_dir.glob("aseprite_mcp_*")}
    assert after_ok_files == before_files

    def fake_run_fail(cmd: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 2, stdout="", stderr="Lua error: boom")

    with patch("aseprite_runner.subprocess.run", side_effect=fake_run_fail):
        result = server.get_sprite_info("missing.aseprite")
        assert result.is_error is True
        err_payload = json.loads(result.content[0].text)
        assert err_payload["returncode"] == 2
        assert "Lua error: boom" in err_payload["stderr"]

    after_fail_files = {p.name for p in temp_dir.glob("aseprite_mcp_*")}
    assert after_fail_files == before_files


def test_idle_animation_4_frames_tool_orchestration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify the 4-frame Idle animation pipeline (duplicate, shift Y, timing, tag)."""
    fake_exe = tmp_path / "aseprite.exe"
    fake_exe.write_text("", encoding="utf-8")
    monkeypatch.setenv("ASEPRITE_PATH", str(fake_exe))

    sprite_file = tmp_path / "hero_idle.aseprite"
    sprite_file.write_bytes(b"mock")
    captured_scripts: list[str] = []

    def fake_run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
        lua_path = Path(cmd[3])
        content = lua_path.read_text(encoding="utf-8")
        captured_scripts.append(content)

        res_path: Path | None = None
        for line in content.splitlines():
            if line.startswith("local PARAMS ="):
                marker = 'result_json_path = "'
                start = line.index(marker) + len(marker)
                end = line.index('"', start)
                res_path = Path(line[start:end].replace("\\\\", "\\"))
                break
        assert res_path is not None

        if "Add or Duplicate Frame" in content:
            res_path.write_text(json.dumps({"ok": True, "frame_number": 2, "frames_count": 4}), encoding="utf-8")
        elif "Shift Cel Content" in content:
            res_path.write_text(json.dumps({"ok": True, "dy": -1}), encoding="utf-8")
        elif "Set Frame Duration" in content:
            res_path.write_text(json.dumps({"ok": True, "updated_frames": [{"frame_number": 1, "duration_ms": 150}]}), encoding="utf-8")
        elif "Create Animation Tag" in content:
            res_path.write_text(
                json.dumps({"ok": True, "tag": {"name": "Idle", "from_frame": 1, "to_frame": 4, "ani_dir": "forward"}}),
                encoding="utf-8",
            )
        else:
            res_path.write_text(
                json.dumps(
                    {
                        "ok": True,
                        "width": 16,
                        "height": 16,
                        "frames_count": 4,
                        "frame_durations": [
                            {"frame_number": 1, "duration_ms": 150},
                            {"frame_number": 2, "duration_ms": 150},
                            {"frame_number": 3, "duration_ms": 120},
                            {"frame_number": 4, "duration_ms": 120},
                        ],
                        "tags": [{"name": "Idle", "from_frame": 1, "to_frame": 4, "ani_dir": "forward"}],
                    }
                ),
                encoding="utf-8",
            )
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    with patch("aseprite_runner.subprocess.run", side_effect=fake_run):
        for _ in range(3):
            dup = server.add_or_duplicate_frame(str(sprite_file), source_frame=1)
            assert not dup.is_error
        shift = server.shift_cel_content(str(sprite_file), "Body", frame_number=2, dx=0, dy=-1, wrap=False)
        assert not shift.is_error
        timing = server.set_frame_duration(
            str(sprite_file),
            [
                FrameDurationItem(frame_number=1, duration_ms=150),
                FrameDurationItem(frame_number=2, duration_ms=150),
                FrameDurationItem(frame_number=3, duration_ms=120),
                FrameDurationItem(frame_number=4, duration_ms=120),
            ],
        )
        assert not timing.is_error
        tag = server.create_animation_tag(str(sprite_file), "Idle", from_frame=1, to_frame=4, ani_dir="forward")
        assert not tag.is_error
        info = server.get_sprite_info(str(sprite_file))
        assert not info.is_error
        info_data = json.loads(info.content[0].text)
        assert info_data["frames_count"] == 4
        assert info_data["tags"][0]["name"] == "Idle"
        assert len(info_data["frame_durations"]) == 4

    assert any("tag.aniDir = dir_val" in s for s in captured_scripts)
    assert any("f.duration = item.duration_ms / 1000.0" in s for s in captured_scripts)
