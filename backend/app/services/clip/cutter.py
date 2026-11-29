"""Cut a moment out of a source video as a 1080×1920 vertical clip, in one of two layouts,
with creative controls for playback speed, audio volume, and color styling.

fill  Centre-crop to 9:16 so the frame fills the screen (zoomed in). Speaker tracking is a
      later upgrade. Portrait sources are fitted and padded instead of cropped further.
blur  Keep the whole frame: the original sits centred at full width, and a blurred, darkened
      copy of itself fills the space above and below. Nothing is cropped away.
"""
from __future__ import annotations

from pathlib import Path

from app.core.media import encode

LAYOUTS = ("fill", "blur")

COLOR_FILTERS: dict[str, str] = {
    "none": "",
    "vibrant": "eq=contrast=1.15:saturation=1.35:brightness=0.02",
    "warm": "colorbalance=rs=0.08:gs=0.03:bs=-0.08,eq=saturation=1.1",
    "cool": "colorbalance=rs=-0.06:gs=0.0:bs=0.12,eq=saturation=1.05",
    "dramatic": "hue=s=0,eq=contrast=1.25:brightness=-0.04",
}

# Each layout is a "head" (cut the source down to what's kept) and a "frame" (scale and place it
# on the 1080×1920 canvas), so build_vf can colour-grade in between, at source size.
FILL_HEAD = "crop='min(iw,ih*9/16)':'min(ih,iw*16/9)'"
FILL_FRAME = "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1"
FILL_FILTER = f"{FILL_HEAD},{FILL_FRAME}"

# Big sources (4K phone video) are shrunk to fit 1080×1920 once, up front, so neither branch
# below rescales full 4K frames (that alone made a 30 s cut take ~40% longer). The background
# is blurred at quarter size (much cheaper than blurring 1080×1920) then scaled up; it's blurred,
# so it uses the fastest scaler.
BLUR_HEAD = "scale='min(iw,1080)':'min(ih,1920)':force_original_aspect_ratio=decrease:flags=bilinear"
BLUR_FRAME = (
    "split=2[bg][fg];"
    "[bg]scale=270:480:force_original_aspect_ratio=increase:flags=fast_bilinear,crop=270:480,boxblur=12:3,"
    "scale=1080:1920:flags=fast_bilinear,eq=brightness=-0.12:saturation=1.15[bgb];"
    "[fg]scale=1080:1920:force_original_aspect_ratio=decrease[fgs];"
    "[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1"
)
BLUR_FILTER = f"{BLUR_HEAD},{BLUR_FRAME}"


def build_vf(layout: str = "fill", speed: float = 1.0, color_filter: str = "none") -> str:
    """Combines vertical framing, color filter, and time-scale PTS manipulation.

    The colour grade runs before the frame is scaled up to 1080×1920: it's per-pixel, so it looks
    the same, but on a 1080p source it touches a third of the pixels. Measured on an 8 s cut of a
    1080p source: "cool"/"warm" fill 9.6 s -> 4.8 s, blur 10.2 s -> 7.5 s."""
    head, frame = (BLUR_HEAD, BLUR_FRAME) if layout == "blur" else (FILL_HEAD, FILL_FRAME)
    parts = [head]
    col = COLOR_FILTERS.get(color_filter or "none", "")
    if col:
        parts.append(col)
    parts.append(frame)
    if abs(speed - 1.0) > 0.01:
        parts.append(f"setpts=(1/{speed:.4f})*PTS")
    return ",".join(parts)


def build_af(speed: float = 1.0, volume: float = 1.0) -> list[str]:
    """Builds audio filter args for tempo and volume scaling."""
    parts = []
    if abs(volume - 1.0) > 0.01:
        parts.append(f"volume={max(0.0, volume):.2f}")
    if abs(speed - 1.0) > 0.01:
        # atempo accepts 0.5 to 2.0
        clamped = max(0.5, min(2.0, speed))
        parts.append(f"atempo={clamped:.4f}")
    return ["-af", ",".join(parts)] if parts else []


def cut_vertical(
    src: Path,
    start_s: float,
    end_s: float,
    dst: Path,
    layout: str = "fill",
    speed: float = 1.0,
    volume: float = 1.0,
    color_filter: str = "none",
) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    vf = build_vf(layout=layout, speed=speed, color_filter=color_filter)
    af_args = build_af(speed=speed, volume=volume)

    encode([
        "-ss", f"{start_s:.2f}", "-i", str(src), "-t", f"{end_s - start_s:.2f}",
        "-vf", vf,
        *af_args,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
        str(dst),
    ])
    return dst
