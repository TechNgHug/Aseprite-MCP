"""Tests for Lua template rendering, escaping, and syntactic structure."""

from __future__ import annotations

import re

import pytest

from aseprite_runner import TEMPLATES_DIR, render_lua_script, to_lua_literal

ALL_TEMPLATES = [
    ("create_sprite.lua.tmpl", {"width": 32, "height": 32, "color_mode": "rgba", "output_path": "out.aseprite"}),
    ("add_layer_and_cel.lua.tmpl", {"file_path": "in.aseprite", "layer_name": "Foreground", "frame_number": 2}),
    (
        "draw_pixels.lua.tmpl",
        {
            "file_path": "in.aseprite",
            "layer_name": "Layer 1",
            "frame_number": 1,
            "pixels": [{"x": 0, "y": 0, "hex_color": "#FF0000FF"}],
        },
    ),
    (
        "draw_primitive.lua.tmpl",
        {
            "file_path": "in.aseprite",
            "layer_name": "Outline",
            "shape": "rect",
            "coords": {"x1": 1, "y1": 1, "x2": 10, "y2": 10},
            "hex_color": "#00FF00FF",
            "fill": True,
            "frame_number": 1,
        },
    ),
    ("apply_palette.lua.tmpl", {"file_path": "in.aseprite", "colors": ["#000000FF", "#FFFFFFFF"]}),
    (
        "export_sprite.lua.tmpl",
        {
            "file_path": "in.aseprite",
            "output_path": "sheet.png",
            "metadata_json_path": "sheet.json",
            "scale": 2,
            "export_spritesheet": True,
        },
    ),
    ("get_sprite_info.lua.tmpl", {"file_path": "in.aseprite"}),
    (
        "render_preview.lua.tmpl",
        {"file_path": "in.aseprite", "frame_number": 1, "preview_png_path": "preview.png"},
    ),
    (
        "add_or_duplicate_frame.lua.tmpl",
        {"file_path": "in.aseprite", "source_frame": 1, "insert_at": 2},
    ),
    (
        "set_frame_duration.lua.tmpl",
        {
            "file_path": "in.aseprite",
            "frame_durations": [{"frame_number": 1, "duration_ms": 120}],
        },
    ),
    (
        "create_animation_tag.lua.tmpl",
        {
            "file_path": "in.aseprite",
            "tag_name": "Idle",
            "from_frame": 1,
            "to_frame": 4,
            "ani_dir": "pingpong",
        },
    ),
    (
        "shift_cel_content.lua.tmpl",
        {
            "file_path": "in.aseprite",
            "layer_name": "Body",
            "frame_number": 2,
            "dx": 0,
            "dy": -1,
            "wrap": False,
        },
    ),
    (
        "generate_tween_frames.lua.tmpl",
        {
            "file_path": "in.aseprite",
            "layer_name": "Body",
            "start_frame": 1,
            "end_frame": 2,
            "steps": 2,
            "effect": "flash_color",
            "target_hex_color": "#FFFFFFFF",
        },
    ),
    (
        "apply_outline.lua.tmpl",
        {
            "file_path": "in.aseprite",
            "layer_name": "Hero",
            "frame_number": None,
            "hex_color": "#FFFFFF",
            "connectivity": "4-way",
            "inner": False,
        },
    ),
    (
        "add_drop_shadow.lua.tmpl",
        {
            "file_path": "in.aseprite",
            "source_layer": "Hero",
            "shadow_layer": "Shadow",
            "frame_number": 1,
            "offset_x": 0,
            "offset_y": 2,
            "hex_color": "#1a1a2e",
            "opacity": 128,
            "flatten_oval": True,
        },
    ),
    (
        "generate_particle_burst.lua.tmpl",
        {
            "file_path": "in.aseprite",
            "layer_name": "Particles",
            "start_frame": 1,
            "num_frames": 6,
            "origin_x": 16,
            "origin_y": 16,
            "particle_count": 20,
            "colors": ["#FFFFFF", "#FDE047", "#F97316", "#6B7280"],
            "preset": "explosion",
            "seed": 42,
        },
    ),
    (
        "draw_motion_trail.lua.tmpl",
        {
            "file_path": "in.aseprite",
            "source_layer": "Hero",
            "trail_layer": "MotionTrail",
            "frame_number": 4,
            "trail_steps": 3,
            "hex_color": "#00f5d4",
        },
    ),
]


def _strip_lua_strings_and_comments(src: str) -> str:
    """Remove Lua comments and quoted strings for lightweight structural checks."""
    out: list[str] = []
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        if src[i : i + 2] == "--":
            while i < n and src[i] != "\n":
                i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
            i += 1
            while i < n:
                if src[i] == "\\":
                    i += 2
                    continue
                if src[i] == quote:
                    i += 1
                    break
                i += 1
            out.append(" ")
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def test_to_lua_literal_escapes_special_characters() -> None:
    literal = to_lua_literal('C:\\art\\hero "v1"\nline2')
    assert literal == '"C:\\\\art\\\\hero \\"v1\\"\\nline2"'


def test_to_lua_literal_quotes_reserved_keys() -> None:
    literal = to_lua_literal({"end": 1, "normal_key": True, "bad-key": "x"})
    assert '["end"] = 1' in literal
    assert "normal_key = true" in literal
    assert '["bad-key"] = "x"' in literal


@pytest.mark.parametrize(("template_name", "params"), ALL_TEMPLATES)
def test_render_lua_script_balanced_blocks_and_delimiters(
    template_name: str, params: dict
) -> None:
    full_params = {**params, "result_json_path": "/tmp/result.json"}
    lua_code = render_lua_script(template_name, full_params)

    assert "local PARAMS =" in lua_code
    assert "run_safely(" in lua_code

    stripped = _strip_lua_strings_and_comments(lua_code)
    assert stripped.count("(") == stripped.count(")"), f"Unbalanced parens in {template_name}"
    assert stripped.count("{") == stripped.count("}"), f"Unbalanced braces in {template_name}"

    openers = len(re.findall(r"\b(?:function|if|for|while)\b", stripped))
    # Every `do` without `for`/`while` opens a block too, while `for ... do` / `while ... do` shares one `end`.
    ends = len(re.findall(r"\bend\b", stripped))
    assert openers == ends, f"Unbalanced block openers ({openers}) vs end ({ends}) in {template_name}"


def test_all_template_files_exist() -> None:
    expected = {name for name, _ in ALL_TEMPLATES} | {"common.lua"}
    actual = {p.name for p in TEMPLATES_DIR.iterdir() if p.is_file()}
    assert expected.issubset(actual)
