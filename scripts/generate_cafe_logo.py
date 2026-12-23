"""Generate a crisp, warm minimalist cafe logo for Web favicon and Android app.

Palette:
  - Background: deep teal #0F766E
  - Cup & saucer: warm cream #FFFDF7
  - Steam / accent: golden amber #F59E0B
"""
from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
WEB_PUBLIC = ROOT / "web" / "public"
MOBILE_IMG = ROOT / "mobile" / "assets" / "images"
ANDROID_RES = ROOT / "mobile" / "android" / "app" / "src" / "main" / "res"

BG = (15, 118, 110, 255)      # #0F766E
CREAM = (255, 253, 247, 255)  # #FFFDF7
AMBER = (245, 158, 11, 255)   # #F59E0B
TEAL_DARK = (13, 94, 88, 255)

SVG_CONTENT = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">
  <rect width="128" height="128" rx="28" fill="#0F766E"/>
  <!-- Steam curves -->
  <path d="M47 40 C43 32, 51 27, 47 19" fill="none" stroke="#F59E0B" stroke-width="5.5" stroke-linecap="round"/>
  <path d="M64 38 C60 29, 68 24, 64 16" fill="none" stroke="#F59E0B" stroke-width="5.5" stroke-linecap="round"/>
  <path d="M81 40 C77 32, 85 27, 81 19" fill="none" stroke="#F59E0B" stroke-width="5.5" stroke-linecap="round"/>
  <!-- Cup handle -->
  <path d="M88 57 H96 C105 57, 105 79, 96 79 H87" fill="none" stroke="#FFFDF7" stroke-width="7.5" stroke-linecap="round" stroke-linejoin="round"/>
  <!-- Cup body -->
  <path d="M32 50 H92 V74 C92 90, 79 98, 62 98 C45 98, 32 90, 32 74 Z" fill="#FFFDF7"/>
  <!-- Subtle coffee stripe -->
  <rect x="40" y="57" width="44" height="7" rx="3.5" fill="#0F766E" opacity="0.22"/>
  <!-- Saucer -->
  <rect x="24" y="102" width="76" height="8" rx="4" fill="#FFFDF7"/>
</svg>
"""


def render_logo(size: int, *, rounded: bool = True) -> Image.Image:
    # Render at 4x for crisp antialiasing then downsample with LANCZOS
    s = size * 4
    img = Image.new("RGBA", (s, s), BG if not rounded else (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    if rounded:
        pad = 0
        radius = int(s * 0.22)
        draw.rounded_rectangle([pad, pad, s - 1, s - 1], radius=radius, fill=BG)

    # Steam lines (simplified smooth polylines)
    sw = max(4, int(s * 0.044))
    for cx in (0.37, 0.50, 0.63):
        x0 = s * cx
        top = s * (0.13 if cx == 0.50 else 0.16)
        bot = s * 0.31
        pts = [
            (x0, bot),
            (x0 - s * 0.025, bot - (bot - top) * 0.33),
            (x0 + s * 0.025, bot - (bot - top) * 0.66),
            (x0, top),
        ]
        draw.line(pts, fill=AMBER, width=sw, joint="curve")
        for px, py in (pts[0], pts[-1]):
            r = sw / 2
            draw.ellipse([px - r, py - r, px + r, py + r], fill=AMBER)

    # Cup handle (ring on right side)
    hw = max(4, int(s * 0.056))
    draw.arc(
        [int(s * 0.63), int(s * 0.44), int(s * 0.83), int(s * 0.63)],
        start=270,
        end=90,
        fill=CREAM,
        width=hw,
    )

    # Cup body: rounded bottom rectangle with flat top
    left = int(s * 0.25)
    right = int(s * 0.72)
    top_y = int(s * 0.39)
    bot_y = int(s * 0.76)
    body_r = int(s * 0.18)
    draw.rounded_rectangle([left, top_y, right, bot_y], radius=body_r, fill=CREAM)
    draw.rectangle([left, top_y, right, top_y + body_r], fill=CREAM)

    # Subtle coffee surface stripe near rim
    draw.rounded_rectangle(
        [int(s * 0.31), int(s * 0.445), int(s * 0.66), int(s * 0.495)],
        radius=int(s * 0.025),
        fill=(15, 118, 110, 56),
    )

    # Saucer
    draw.rounded_rectangle(
        [int(s * 0.19), int(s * 0.795), int(s * 0.78), int(s * 0.858)],
        radius=int(s * 0.032),
        fill=CREAM,
    )

    # Subtle bottom shadow line under saucer
    draw.rounded_rectangle(
        [int(s * 0.26), int(s * 0.862), int(s * 0.71), int(s * 0.875)],
        radius=int(s * 0.008),
        fill=TEAL_DARK,
    )

    return img.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    WEB_PUBLIC.mkdir(parents=True, exist_ok=True)
    MOBILE_IMG.mkdir(parents=True, exist_ok=True)

    (WEB_PUBLIC / "favicon.svg").write_text(SVG_CONTENT, encoding="utf-8")
    render_logo(64).save(WEB_PUBLIC / "favicon.png", "PNG")
    render_logo(180).save(WEB_PUBLIC / "apple-touch-icon.png", "PNG")
    render_logo(512).save(MOBILE_IMG / "cafe_logo.png", "PNG")

    mipmap_sizes = {
        "mipmap-mdpi": 48,
        "mipmap-hdpi": 72,
        "mipmap-xhdpi": 96,
        "mipmap-xxhdpi": 144,
        "mipmap-xxxhdpi": 192,
    }
    for folder, px in mipmap_sizes.items():
        target = ANDROID_RES / folder
        target.mkdir(parents=True, exist_ok=True)
        render_logo(px).save(target / "ic_launcher.png", "PNG")

    # iOS AppIcon.appiconset — MUST be opaque RGB PNG (no alpha channel) for Apple validation
    ios_iconset = ROOT / "mobile" / "ios" / "Runner" / "Assets.xcassets" / "AppIcon.appiconset"
    if ios_iconset.exists():
        ios_icons = {
            "Icon-App-20x20@1x.png": 20,
            "Icon-App-20x20@2x.png": 40,
            "Icon-App-20x20@3x.png": 60,
            "Icon-App-29x29@1x.png": 29,
            "Icon-App-29x29@2x.png": 58,
            "Icon-App-29x29@3x.png": 87,
            "Icon-App-40x40@1x.png": 40,
            "Icon-App-40x40@2x.png": 80,
            "Icon-App-40x40@3x.png": 120,
            "Icon-App-60x60@2x.png": 120,
            "Icon-App-60x60@3x.png": 180,
            "Icon-App-76x76@1x.png": 76,
            "Icon-App-76x76@2x.png": 152,
            "Icon-App-83.5x83.5@2x.png": 167,
            "Icon-App-1024x1024@1x.png": 1024,
        }
        for filename, px in ios_icons.items():
            render_logo(px, rounded=False).convert("RGB").save(ios_iconset / filename, "PNG")

    print("Cafe logo assets generated successfully.")


if __name__ == "__main__":
    main()
