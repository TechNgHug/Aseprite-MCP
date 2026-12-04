"""Pydantic v2 input/output schemas and validators for Aseprite MCP."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ColorMode = Literal["rgba", "indexed", "grayscale"]
ShapeType = Literal["rect", "circle", "line"]
AniDirType = Literal["forward", "reverse", "pingpong"]
TweenEffectType = Literal["fade", "slide", "flash_color"]
ConnectivityType = Literal["4-way", "8-way"]
ParticlePresetType = Literal["explosion", "sparks", "dust", "magic_aura"]

_HEX_RE = re.compile(r"^#?(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def parse_hex_color(value: str) -> tuple[int, int, int, int, str]:
    """Validate and normalize a hex color string to (r, g, b, a, canonical_hex).

    Supports #RGB, #RGBA, #RRGGBB, and #RRGGBBAA (with or without leading '#').
    """
    if not isinstance(value, str):
        raise ValueError("Hex color must be a string.")
    raw = value.strip()
    if not _HEX_RE.match(raw):
        raise ValueError(
            f"Invalid hex color '{value}'. Expected #RGB, #RGBA, #RRGGBB, or #RRGGBBAA."
        )
    hex_digits = raw.lstrip("#")
    if len(hex_digits) in (3, 4):
        hex_digits = "".join(ch * 2 for ch in hex_digits)
    if len(hex_digits) == 6:
        hex_digits += "FF"

    r = int(hex_digits[0:2], 16)
    g = int(hex_digits[2:4], 16)
    b = int(hex_digits[4:6], 16)
    a = int(hex_digits[6:8], 16)
    canonical = f"#{hex_digits.upper()}"
    return r, g, b, a, canonical


def normalize_hex_color(value: str) -> str:
    """Return canonical #RRGGBBAA hex color string."""
    return parse_hex_color(value)[4]


class StrictBaseModel(BaseModel):
    """Base model forbidding unexpected fields for strict MCP validation."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PixelInput(StrictBaseModel):
    """Single pixel drawing instruction."""

    x: int = Field(..., description="X coordinate (0-based from left).")
    y: int = Field(..., description="Y coordinate (0-based from top).")
    hex_color: str = Field(
        ...,
        description="Hex color string (e.g. '#FF0000' or '#FF0000FF').",
    )

    @field_validator("hex_color")
    @classmethod
    def _validate_hex(cls, v: str) -> str:
        return normalize_hex_color(v)


class CoordsInput(StrictBaseModel):
    """Bounding / endpoint coordinates for geometric primitives."""

    x1: int = Field(..., description="Start / top-left X coordinate.")
    y1: int = Field(..., description="Start / top-left Y coordinate.")
    x2: int = Field(..., description="End / bottom-right X coordinate.")
    y2: int = Field(..., description="End / bottom-right Y coordinate.")


class CreateSpriteInput(StrictBaseModel):
    """Parameters for creating a new .aseprite sprite."""

    width: int = Field(..., gt=0, le=8192, description="Canvas width in pixels (1-8192).")
    height: int = Field(..., gt=0, le=8192, description="Canvas height in pixels (1-8192).")
    color_mode: ColorMode = Field(
        default="rgba",
        description="Color mode: 'rgba', 'indexed', or 'grayscale'.",
    )
    output_path: str = Field(
        ...,
        min_length=1,
        description="Output file path (typically ending in .aseprite or .ase).",
    )


class AddLayerAndCelInput(StrictBaseModel):
    """Parameters for adding a layer and cel at a target frame."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")
    layer_name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Name of the layer to create or select.",
    )
    frame_number: int = Field(
        default=1,
        ge=1,
        le=10000,
        description="1-based frame index where an empty cel will be created.",
    )


class DrawPixelsInput(StrictBaseModel):
    """Parameters for batch pixel drawing on a layer/frame."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")
    layer_name: str = Field(..., min_length=1, description="Target layer name.")
    frame_number: int = Field(
        default=1,
        ge=1,
        le=10000,
        description="1-based target frame index.",
    )
    pixels: list[PixelInput] = Field(
        ...,
        min_length=1,
        max_length=100000,
        description="List of pixels {x, y, hex_color} to draw.",
    )


class DrawPrimitiveInput(StrictBaseModel):
    """Parameters for drawing geometric primitives (rect, circle, line)."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")
    layer_name: str = Field(..., min_length=1, description="Target layer name.")
    shape: ShapeType = Field(
        ...,
        description="Geometric shape to draw: 'rect', 'circle', or 'line'.",
    )
    coords: CoordsInput = Field(
        ...,
        description="Coordinates {x1, y1, x2, y2} defining the shape bounds or endpoints.",
    )
    hex_color: str = Field(
        ...,
        description="Stroke/fill hex color (e.g. '#00FF88').",
    )
    fill: bool = Field(
        default=False,
        description="Whether to fill the shape (applies to 'rect' and 'circle').",
    )
    frame_number: int = Field(
        default=1,
        ge=1,
        le=10000,
        description="1-based target frame index (default 1).",
    )

    @field_validator("hex_color")
    @classmethod
    def _validate_hex(cls, v: str) -> str:
        return normalize_hex_color(v)


class ApplyPaletteInput(StrictBaseModel):
    """Parameters for overriding or loading a custom palette."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")
    colors: list[str] = Field(
        ...,
        min_length=1,
        max_length=256,
        description="List of hex color strings (1-256 colors) for the sprite palette.",
    )

    @field_validator("colors")
    @classmethod
    def _validate_colors(cls, v: list[str]) -> list[str]:
        return [normalize_hex_color(c) for c in v]


class ExportSpriteInput(StrictBaseModel):
    """Parameters for exporting a sprite to PNG, GIF, or Sprite Sheet + JSON."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")
    output_path: str = Field(
        ...,
        min_length=1,
        description="Destination path (.png, .gif, etc.). When export_spritesheet=True, also writes <stem>.json.",
    )
    scale: int = Field(
        default=1,
        ge=1,
        le=32,
        description="Integer upscaling factor (1-32, nearest-neighbor crisp pixel scaling).",
    )
    export_spritesheet: bool = Field(
        default=False,
        description="If true, packs frames into a sprite sheet PNG and exports JSON metadata.",
    )


class GetSpriteInfoInput(StrictBaseModel):
    """Parameters for inspecting sprite metadata."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")


class AddOrDuplicateFrameInput(StrictBaseModel):
    """Parameters for adding an empty frame or duplicating an existing frame."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")
    source_frame: int | None = Field(
        default=None,
        ge=1,
        le=10000,
        description="Optional 1-based frame number to duplicate. If omitted, inserts an empty frame.",
    )
    insert_at: int | None = Field(
        default=None,
        ge=1,
        le=10001,
        description="Optional 1-based insertion index. Defaults to appending at the end of the timeline.",
    )


class FrameDurationItem(StrictBaseModel):
    """Frame duration specification in milliseconds."""

    frame_number: int = Field(..., ge=1, le=10000, description="1-based frame index.")
    duration_ms: int = Field(
        ...,
        ge=1,
        le=60000,
        description="Frame duration in milliseconds (e.g. 100).",
    )


class SetFrameDurationInput(StrictBaseModel):
    """Parameters for updating frame durations on a sprite timeline."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")
    frame_durations: list[FrameDurationItem] = Field(
        ...,
        min_length=1,
        max_length=10000,
        description="List of {frame_number, duration_ms} entries to apply.",
    )


class CreateAnimationTagInput(StrictBaseModel):
    """Parameters for creating an animation tag on the timeline."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")
    tag_name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Tag name (e.g. 'Idle', 'Walk', 'Attack').",
    )
    from_frame: int = Field(..., ge=1, le=10000, description="1-based start frame of the tag.")
    to_frame: int = Field(..., ge=1, le=10000, description="1-based end frame of the tag.")
    ani_dir: AniDirType = Field(
        default="forward",
        description="Playback direction: 'forward', 'reverse', or 'pingpong'.",
    )

    @model_validator(mode="after")
    def _check_frame_order(self) -> CreateAnimationTagInput:
        if self.to_frame < self.from_frame:
            raise ValueError(
                f"to_frame ({self.to_frame}) must be greater than or equal to from_frame ({self.from_frame})."
            )
        return self


class ShiftCelContentInput(StrictBaseModel):
    """Parameters for shifting cel pixels along X/Y axes."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")
    layer_name: str = Field(..., min_length=1, description="Target layer name.")
    frame_number: int = Field(..., ge=1, le=10000, description="1-based target frame index.")
    dx: int = Field(..., ge=-8192, le=8192, description="Horizontal pixel shift (positive = right).")
    dy: int = Field(..., ge=-8192, le=8192, description="Vertical pixel shift (positive = down).")
    wrap: bool = Field(
        default=False,
        description="If true, wraps pixels around canvas edges (useful for scrolling backgrounds).",
    )


class GenerateTweenFramesInput(StrictBaseModel):
    """Parameters for generating intermediate tween frames between start_frame and end_frame."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")
    layer_name: str = Field(..., min_length=1, description="Target layer name.")
    start_frame: int = Field(..., ge=1, le=10000, description="1-based starting frame index.")
    end_frame: int = Field(..., ge=1, le=10000, description="1-based ending frame index.")
    steps: int = Field(
        ...,
        ge=1,
        le=200,
        description="Number of intermediate frames to insert between start_frame and end_frame.",
    )
    effect: TweenEffectType = Field(
        ...,
        description="Tween effect: 'fade', 'slide', or 'flash_color'.",
    )
    target_hex_color: str | None = Field(
        default=None,
        description="Target hex color for 'flash_color' effect (defaults to '#FFFFFFFF' if omitted).",
    )

    @field_validator("target_hex_color")
    @classmethod
    def _validate_target_hex(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return normalize_hex_color(v)

    @model_validator(mode="after")
    def _check_frames(self) -> GenerateTweenFramesInput:
        if self.end_frame <= self.start_frame:
            raise ValueError(
                f"end_frame ({self.end_frame}) must be greater than start_frame ({self.start_frame})."
            )
        return self


class ApplyOutlineInput(StrictBaseModel):
    """Parameters for applying a 4-way or 8-way pixel outline."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")
    layer_name: str = Field(..., min_length=1, description="Target layer name.")
    frame_number: int | None = Field(
        default=None,
        ge=1,
        le=10000,
        description="Optional 1-based frame index. If omitted, outlines all frames on the layer.",
    )
    hex_color: str = Field(
        default="#000000",
        description="Outline hex color (default '#000000').",
    )
    connectivity: ConnectivityType = Field(
        default="4-way",
        description="Neighbor connectivity: '4-way' (cardinal) or '8-way' (includes diagonals).",
    )
    inner: bool = Field(
        default=False,
        description="If true, draws an inner border inside opaque edges instead of an outer outline.",
    )

    @field_validator("hex_color")
    @classmethod
    def _validate_hex(cls, v: str) -> str:
        return normalize_hex_color(v)


class AddDropShadowInput(StrictBaseModel):
    """Parameters for generating a silhouette or flattened-oval drop shadow layer."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")
    source_layer: str = Field(..., min_length=1, description="Source character/object layer name.")
    shadow_layer: str = Field(
        default="Shadow",
        min_length=1,
        max_length=255,
        description="Destination shadow layer name placed beneath source_layer.",
    )
    frame_number: int | None = Field(
        default=None,
        ge=1,
        le=10000,
        description="Optional 1-based frame index. If omitted, generates shadow for all frames.",
    )
    offset_x: int = Field(default=0, ge=-4096, le=4096, description="Horizontal shadow offset in pixels.")
    offset_y: int = Field(default=2, ge=-4096, le=4096, description="Vertical shadow offset in pixels.")
    hex_color: str = Field(default="#1a1a2e", description="Shadow color in hex (default '#1a1a2e').")
    opacity: int = Field(default=128, ge=0, le=255, description="Shadow cel opacity (0-255).")
    flatten_oval: bool = Field(
        default=False,
        description="If true, draws a flat oval shadow beneath the bottom bounding box of source_layer.",
    )

    @field_validator("hex_color")
    @classmethod
    def _validate_hex(cls, v: str) -> str:
        return normalize_hex_color(v)


class GenerateParticleBurstInput(StrictBaseModel):
    """Parameters for multi-frame procedural pixel particle effects."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")
    layer_name: str = Field(..., min_length=1, description="Target particle layer name.")
    start_frame: int = Field(..., ge=1, le=10000, description="1-based frame where the burst begins.")
    num_frames: int = Field(..., ge=1, le=200, description="Total frames to generate for the burst.")
    origin_x: int = Field(..., description="Origin X coordinate of the burst.")
    origin_y: int = Field(..., description="Origin Y coordinate of the burst.")
    particle_count: int = Field(..., ge=1, le=1000, description="Number of particles to simulate (1-1000).")
    colors: list[str] = Field(
        ...,
        min_length=1,
        max_length=64,
        description="Ordered list of hex colors representing particle color progression.",
    )
    preset: ParticlePresetType = Field(
        ...,
        description="Particle physics preset: 'explosion', 'sparks', 'dust', or 'magic_aura'.",
    )
    seed: int | None = Field(
        default=None,
        description="Optional integer RNG seed for deterministic, reproducible bursts.",
    )

    @field_validator("colors")
    @classmethod
    def _validate_colors(cls, v: list[str]) -> list[str]:
        return [normalize_hex_color(c) for c in v]


class DrawMotionTrailInput(StrictBaseModel):
    """Parameters for generating tinted after-image motion trails from prior frames."""

    file_path: str = Field(..., min_length=1, description="Path to existing .aseprite file.")
    source_layer: str = Field(..., min_length=1, description="Source layer whose prior frames form the trail.")
    trail_layer: str = Field(
        default="MotionTrail",
        min_length=1,
        max_length=255,
        description="Destination layer placed below source_layer for the motion trail.",
    )
    frame_number: int = Field(..., ge=1, le=10000, description="1-based target frame index.")
    trail_steps: int = Field(
        default=3,
        ge=1,
        le=32,
        description="Number of preceding frames to sample into the trail (1-32).",
    )
    hex_color: str = Field(default="#00f5d4", description="Trail tint color in hex (default '#00f5d4').")

    @field_validator("hex_color")
    @classmethod
    def _validate_hex(cls, v: str) -> str:
        return normalize_hex_color(v)
