"""Draws the app icon, desktop/icon-source.png (1024 px); `npx tauri icon` makes the rest.

    desktop/.venv/bin/python desktop/make_icon.py && cd desktop && npx tauri icon icon-source.png
"""
from pathlib import Path

from PIL import Image, ImageDraw

S = 4096          # drawn large, then scaled down for smooth edges
TEAL = (15, 118, 110)
MINT = (94, 234, 212)
INK = (15, 28, 34)
WHITE = (255, 255, 255)


def u(x):
    return int(x * S / 1024)


img = Image.new('RGBA', (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# Rounded square, inset like macOS app icons.
d.rounded_rectangle([u(100), u(100), u(924), u(924)], radius=u(190), fill=TEAL)

# A page with a folded corner.
left, top, right, bottom, fold = u(270), u(215), u(690), u(790), u(120)
d.polygon([(left, top), (right - fold, top), (right, top + fold), (right, bottom), (left, bottom)], fill=WHITE)
d.polygon([(right - fold, top), (right - fold, top + fold), (right, top + fold)], fill=(204, 232, 228))

# Lines of a question with options: a stem and three option rows with ticks.
d.rounded_rectangle([u(330), u(330), u(560), u(370)], radius=u(20), fill=INK)
for i, y in enumerate((440, 530, 620)):
    cx, cy, r = u(350), u(y + 20), u(22)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=TEAL, width=u(9), fill=TEAL if i == 1 else None)
    d.rounded_rectangle([u(395), u(y + 6), u(600 if i != 2 else 540), u(y + 34)], radius=u(14), fill=(148, 163, 172))

# A mint badge with an arrow: Word in, Moodle out.
cx, cy, r = u(690), u(720), u(160)
d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=MINT, outline=TEAL, width=u(22))
w = u(30)
d.line([(cx - u(70), cy), (cx + u(55), cy)], fill=INK, width=w)
d.polygon([(cx + u(85), cy), (cx + u(20), cy - u(62)), (cx + u(20), cy + u(62))], fill=INK)

out = Path(__file__).with_name('icon-source.png')
img.resize((1024, 1024), Image.LANCZOS).save(out)
print(out)
