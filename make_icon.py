#!/usr/bin/env python3
"""
make_icon.py - generates the Geant4 Project Builder app icon.

Produces app_icon.ico (multi-resolution, for Windows shortcuts/taskbar) and
app_icon.png (for Linux/macOS window icons).

This draws an ORIGINAL design - a particle-collision motif with "G4" lettering.
It deliberately does not reproduce Geant4's official logo, which is the Geant4
Collaboration's mark, not ours to bundle. If you'd rather use a different image,
just replace app_icon.ico with your own; the app picks up whatever is there.

Requires Pillow:  pip install pillow
Run once:         python make_icon.py
"""

import math
import os

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    raise SystemExit("This script needs Pillow. Install it with:  pip install pillow")

SIZE = 512  # master size, downscaled into the .ico
BG_DARK = (14, 22, 40)
BG_LIGHT = (28, 44, 78)
ACCENT = (255, 150, 40)
ACCENT2 = (80, 200, 255)
ACCENT3 = (150, 240, 180)
WHITE = (245, 248, 255)

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]


def _load_font(size):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _rounded_rect_mask(size, radius):
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return mask


def _vertical_gradient(size, top, bottom):
    grad = Image.new("RGB", (1, size))
    for y in range(size):
        t = y / max(size - 1, 1)
        grad.putpixel((0, y), (
            int(top[0] + (bottom[0] - top[0]) * t),
            int(top[1] + (bottom[1] - top[1]) * t),
            int(top[2] + (bottom[2] - top[2]) * t),
        ))
    return grad.resize((size, size))


def build_icon():
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

    # Background: soft vertical gradient inside a rounded square.
    bg = _vertical_gradient(SIZE, BG_LIGHT, BG_DARK).convert("RGBA")
    img.paste(bg, (0, 0), _rounded_rect_mask(SIZE, int(SIZE * 0.22)))

    d = ImageDraw.Draw(img)
    cx, cy = SIZE // 2, int(SIZE * 0.46)

    # Incoming beam line from the left.
    d.line([(int(SIZE * 0.06), cy), (cx, cy)], fill=ACCENT2 + (230,),
           width=int(SIZE * 0.022))

    # Outgoing shower of tracks fanning to the right, like a particle interaction.
    # Downward-going tracks are kept shorter so they don't run into the wordmark.
    tracks = [
        (-54, 0.42, ACCENT, 0.020),
        (-30, 0.45, ACCENT3, 0.016),
        (-10, 0.46, ACCENT, 0.018),
        (10, 0.42, ACCENT2, 0.015),
        (28, 0.32, ACCENT, 0.017),
        (48, 0.24, ACCENT3, 0.014),
    ]
    for angle_deg, length, color, width in tracks:
        a = math.radians(angle_deg)
        # Slight curvature so the tracks read as bent by a field, not just rays.
        steps = 26
        pts = []
        for i in range(steps + 1):
            t = i / steps
            r = length * SIZE * t
            bend = a + math.radians(angle_deg) * 0.30 * t
            pts.append((cx + r * math.cos(bend), cy + r * math.sin(bend)))
        d.line(pts, fill=color + (235,), width=max(int(SIZE * width), 2), joint="curve")

    # Interaction vertex.
    vr = int(SIZE * 0.042)
    d.ellipse([cx - vr * 1.9, cy - vr * 1.9, cx + vr * 1.9, cy + vr * 1.9],
              fill=(255, 255, 255, 46))
    d.ellipse([cx - vr, cy - vr, cx + vr, cy + vr], fill=WHITE + (255,))

    # "G4" wordmark along the bottom.
    font = _load_font(int(SIZE * 0.30))
    text = "G4"
    box = d.textbbox((0, 0), text, font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    tx = (SIZE - tw) // 2 - box[0]
    ty = int(SIZE * 0.68) - box[1]
    d.text((tx + 3, ty + 3), text, font=font, fill=(0, 0, 0, 110))   # drop shadow
    d.text((tx, ty), text, font=font, fill=WHITE + (255,))

    return img


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    img = build_icon()

    png_path = os.path.join(here, "app_icon.png")
    img.save(png_path)

    ico_path = os.path.join(here, "app_icon.ico")
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    img.save(ico_path, format="ICO", sizes=sizes)

    print(f"Wrote {ico_path}")
    print(f"Wrote {png_path}")


if __name__ == "__main__":
    main()
