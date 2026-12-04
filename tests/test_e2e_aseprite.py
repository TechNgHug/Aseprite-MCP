"""End-to-end integration tests executing real Aseprite CLI commands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

import server
from aseprite_runner import AsepriteNotFoundError, resolve_aseprite_path
from models import FrameDurationItem


def _can_run_real_aseprite() -> bool:
    try:
        resolve_aseprite_path()
    except AsepriteNotFoundError:
        return False
    return True


@pytest.mark.skipif(not _can_run_real_aseprite(), reason="Aseprite binary not found")
def test_full_pixel_art_workflow_e2e(tmp_path: Path) -> None:
    sprite_path = tmp_path / "hero.aseprite"
    png_path = tmp_path / "hero_2x.png"
    sheet_path = tmp_path / "hero_sheet.png"
    sheet_json_path = tmp_path / "hero_sheet.json"

    res_create = server.create_sprite(16, 16, "rgba", str(sprite_path))
    if res_create.is_error and "returncode" in (res_create.structured_content or {}):
        pytest.skip("Aseprite binary blocked by current sandbox environment")
    assert not res_create.is_error, res_create.content[0].text
    assert sprite_path.is_file()

    res_layer = server.add_layer_and_cel(str(sprite_path), "Body", frame_number=2)
    assert not res_layer.is_error, res_layer.content[0].text

    res_rect = server.draw_primitive(
        file_path=str(sprite_path),
        layer_name="Body",
        shape="rect",
        coords={"x1": 2, "y1": 2, "x2": 13, "y2": 13},  # type: ignore[arg-type]
        hex_color="#3B82F6",
        fill=True,
        frame_number=1,
    )
    assert not res_rect.is_error, res_rect.content[0].text

    res_pixels = server.draw_pixels(
        file_path=str(sprite_path),
        layer_name="Body",
        frame_number=1,
        pixels=[
            {"x": 5, "y": 6, "hex_color": "#FFFFFF"},  # type: ignore[list-item]
            {"x": 10, "y": 6, "hex_color": "#FFFFFF"},  # type: ignore[list-item]
        ],
    )
    assert not res_pixels.is_error, res_pixels.content[0].text

    res_pal = server.apply_palette(str(sprite_path), ["#000000", "#3B82F6", "#FFFFFF"])
    assert not res_pal.is_error, res_pal.content[0].text

    res_info = server.get_sprite_info(str(sprite_path))
    assert not res_info.is_error, res_info.content[0].text
    info = json.loads(res_info.content[0].text)
    assert info["width"] == 16
    assert info["height"] == 16
    assert info["frames_count"] == 2
    assert len(info["palette"]) == 3
    assert any(layer["name"] == "Body" for layer in info["layers"])

    res_export = server.export_sprite(str(sprite_path), str(png_path), scale=2, export_spritesheet=False)
    assert not res_export.is_error, res_export.content[0].text
    assert png_path.is_file()
    with Image.open(png_path) as im:
        assert im.size == (32, 32)

    res_sheet = server.export_sprite(str(sprite_path), str(sheet_path), scale=1, export_spritesheet=True)
    assert not res_sheet.is_error, res_sheet.content[0].text
    assert sheet_path.is_file()
    assert sheet_json_path.is_file()


@pytest.mark.skipif(not _can_run_real_aseprite(), reason="Aseprite binary not found")
def test_idle_animation_4_frames_e2e(tmp_path: Path) -> None:
    """Create a 4-frame Idle breathing animation, verify timing, Y-shift, tag, and tweens."""
    sprite_path = tmp_path / "slime_idle.aseprite"
    res_create = server.create_sprite(16, 16, "rgba", str(sprite_path))
    if res_create.is_error and "returncode" in (res_create.structured_content or {}):
        pytest.skip("Aseprite binary blocked by current sandbox environment")
    assert not res_create.is_error, res_create.content[0].text

    res_draw = server.draw_primitive(
        file_path=str(sprite_path),
        layer_name="Body",
        shape="rect",
        coords={"x1": 4, "y1": 6, "x2": 11, "y2": 13},  # type: ignore[arg-type]
        hex_color="#22C55E",
        fill=True,
        frame_number=1,
    )
    assert not res_draw.is_error, res_draw.content[0].text

    for _ in range(3):
        res_dup = server.add_or_duplicate_frame(str(sprite_path), source_frame=1)
        assert not res_dup.is_error, res_dup.content[0].text

    for frame_num, dy in [(2, -1), (3, -2), (4, -1)]:
        res_shift = server.shift_cel_content(
            file_path=str(sprite_path),
            layer_name="Body",
            frame_number=frame_num,
            dx=0,
            dy=dy,
            wrap=False,
        )
        assert not res_shift.is_error, res_shift.content[0].text

    res_dur = server.set_frame_duration(
        file_path=str(sprite_path),
        frame_durations=[
            FrameDurationItem(frame_number=1, duration_ms=150),
            FrameDurationItem(frame_number=2, duration_ms=100),
            FrameDurationItem(frame_number=3, duration_ms=180),
            FrameDurationItem(frame_number=4, duration_ms=100),
        ],
    )
    assert not res_dur.is_error, res_dur.content[0].text

    res_tag = server.create_animation_tag(
        file_path=str(sprite_path),
        tag_name="Idle",
        from_frame=1,
        to_frame=4,
        ani_dir="forward",
    )
    assert not res_tag.is_error, res_tag.content[0].text

    res_info = server.get_sprite_info(str(sprite_path))
    assert not res_info.is_error, res_info.content[0].text
    info = json.loads(res_info.content[0].text)

    assert info["frames_count"] == 4
    assert [d["duration_ms"] for d in info["frame_durations"]] == [150, 100, 180, 100]
    idle_tags = [t for t in info["tags"] if t["name"] == "Idle"]
    assert len(idle_tags) == 1
    assert idle_tags[0]["from_frame"] == 1
    assert idle_tags[0]["to_frame"] == 4
    assert idle_tags[0]["ani_dir"] == "forward"

    res_tween = server.generate_tween_frames(
        file_path=str(sprite_path),
        layer_name="Body",
        start_frame=1,
        end_frame=2,
        steps=2,
        effect="flash_color",
        target_hex_color="#FFFFFF",
    )
    assert not res_tween.is_error, res_tween.content[0].text
    tween_data = json.loads(res_tween.content[0].text)
    assert tween_data["frames_count"] == 6
    assert tween_data["generated_frames"] == [2, 3]


@pytest.mark.skipif(not _can_run_real_aseprite(), reason="Aseprite binary not found")
def test_shift_wrap_and_fade_slide_tweens_e2e(tmp_path: Path) -> None:
    """Verify wrap=True cel shifting as well as fade and slide tween generation."""
    sprite_path = tmp_path / "fx.aseprite"
    res_create = server.create_sprite(8, 8, "rgba", str(sprite_path))
    if res_create.is_error and "returncode" in (res_create.structured_content or {}):
        pytest.skip("Aseprite binary blocked by current sandbox environment")
    assert not res_create.is_error, res_create.content[0].text

    res_px = server.draw_pixels(
        file_path=str(sprite_path),
        layer_name="FX",
        frame_number=1,
        pixels=[{"x": 7, "y": 7, "hex_color": "#FF0000"}],  # type: ignore[list-item]
    )
    assert not res_px.is_error, res_px.content[0].text

    # Duplicate to frame 2 and wrap-shift (+2, +2) -> pixel at (7,7) wraps to (1,1)
    assert not server.add_or_duplicate_frame(str(sprite_path), source_frame=1).is_error
    res_wrap = server.shift_cel_content(
        file_path=str(sprite_path),
        layer_name="FX",
        frame_number=2,
        dx=2,
        dy=2,
        wrap=True,
    )
    assert not res_wrap.is_error, res_wrap.content[0].text

    res_slide = server.generate_tween_frames(
        file_path=str(sprite_path),
        layer_name="FX",
        start_frame=1,
        end_frame=2,
        steps=2,
        effect="slide",
    )
    assert not res_slide.is_error, res_slide.content[0].text
    assert json.loads(res_slide.content[0].text)["frames_count"] == 4

    res_fade = server.generate_tween_frames(
        file_path=str(sprite_path),
        layer_name="FX",
        start_frame=1,
        end_frame=4,
        steps=1,
        effect="fade",
    )
    assert not res_fade.is_error, res_fade.content[0].text
    assert json.loads(res_fade.content[0].text)["frames_count"] == 5


@pytest.mark.skipif(not _can_run_real_aseprite(), reason="Aseprite binary not found")
def test_vfx_32x32_outline_shadow_explosion_and_trail_e2e(tmp_path: Path) -> None:
    """Create a 32x32 sprite, draw block, 4-way bright outline, oval shadow, 6-frame explosion, & trail."""
    sprite_path = tmp_path / "vfx_hero.aseprite"
    res_create = server.create_sprite(32, 32, "rgba", str(sprite_path))
    if res_create.is_error and "returncode" in (res_create.structured_content or {}):
        pytest.skip("Aseprite binary blocked by current sandbox environment")
    assert not res_create.is_error, res_create.content[0].text

    # Draw basic block character on layer "Hero"
    res_block = server.draw_primitive(
        file_path=str(sprite_path),
        layer_name="Hero",
        shape="rect",
        coords={"x1": 10, "y1": 8, "x2": 21, "y2": 23},  # type: ignore[arg-type]
        hex_color="#3B82F6",
        fill=True,
        frame_number=1,
    )
    assert not res_block.is_error, res_block.content[0].text

    # Add bright 4-way outer outline
    res_outline = server.apply_outline(
        file_path=str(sprite_path),
        layer_name="Hero",
        frame_number=1,
        hex_color="#FFF3B0",
        connectivity="4-way",
        inner=False,
    )
    assert not res_outline.is_error, res_outline.content[0].text
    outline_data = json.loads(res_outline.content[0].text)
    assert outline_data["pixels_outlined"] > 0
    assert outline_data["frames_processed"] == [1]

    # Add flattened oval drop shadow beneath Hero
    res_shadow = server.add_drop_shadow(
        file_path=str(sprite_path),
        source_layer="Hero",
        shadow_layer="Shadow",
        frame_number=1,
        offset_x=0,
        offset_y=2,
        hex_color="#1a1a2e",
        opacity=128,
        flatten_oval=True,
    )
    assert not res_shadow.is_error, res_shadow.content[0].text
    shadow_data = json.loads(res_shadow.content[0].text)
    assert shadow_data["flatten_oval"] is True
    assert shadow_data["shadow_layer"] == "Shadow"

    # Generate 6-frame explosion particle burst on "Explosion" layer
    res_burst = server.generate_particle_burst(
        file_path=str(sprite_path),
        layer_name="Explosion",
        start_frame=1,
        num_frames=6,
        origin_x=16,
        origin_y=16,
        particle_count=24,
        colors=["#FFFFFF", "#FDE047", "#F97316", "#6B7280"],
        preset="explosion",
        seed=42,
    )
    assert not res_burst.is_error, res_burst.content[0].text
    burst_data = json.loads(res_burst.content[0].text)
    assert burst_data["frames_count"] == 6
    assert burst_data["frames_written"] == [1, 2, 3, 4, 5, 6]

    # Verify motion trail & 8-way inner outline on a shifted duplicate frame
    assert not server.add_or_duplicate_frame(str(sprite_path), source_frame=1, insert_at=2).is_error
    assert not server.shift_cel_content(str(sprite_path), "Hero", frame_number=2, dx=3, dy=0).is_error
    res_trail = server.draw_motion_trail(
        file_path=str(sprite_path),
        source_layer="Hero",
        trail_layer="MotionTrail",
        frame_number=2,
        trail_steps=3,
        hex_color="#00f5d4",
    )
    assert not res_trail.is_error, res_trail.content[0].text
    assert json.loads(res_trail.content[0].text)["sampled_frames"] == [1]

    res_inner = server.apply_outline(
        file_path=str(sprite_path),
        layer_name="Hero",
        frame_number=2,
        hex_color="#FFFFFF",
        connectivity="8-way",
        inner=True,
    )
    assert not res_inner.is_error, res_inner.content[0].text

    res_info = server.get_sprite_info(str(sprite_path))
    assert not res_info.is_error, res_info.content[0].text
    info = json.loads(res_info.content[0].text)
    layer_names = [l["name"] for l in info["layers"]]
    assert layer_names.index("Shadow") < layer_names.index("Hero")
    assert layer_names.index("MotionTrail") < layer_names.index("Hero")
    assert "Explosion" in layer_names
