"""Membuat assets/icon.ico (persegi gradasi merah + simbol baterai). Jalankan: python tools/make_icon.py"""
from pathlib import Path

from PIL import Image, ImageDraw

S = 512
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
grad = Image.new("RGBA", (S, S))
px = grad.load()
for y in range(S):
    for x in range(S):
        t = (x + y) / (2 * S)
        px[x, y] = (int(111 + (225 - 111) * t), int(10 + (29 - 10) * t), int(27 + (72 - 27) * t), 255)
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), radius=110, fill=255)
img.paste(grad, (0, 0), mask)
d = ImageDraw.Draw(img)
d.rounded_rectangle((96, 170, 396, 342), radius=26, outline="white", width=22)       # badan baterai
d.rounded_rectangle((408, 224, 440, 288), radius=8, fill="white")                      # kutub
d.polygon([(268, 196), (206, 270), (248, 270), (232, 318), (298, 238), (254, 238)], fill="white")  # petir
out = Path(__file__).resolve().parents[1] / "assets"
out.mkdir(exist_ok=True)
img.save(out / "icon.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
img.resize((256, 256)).save(out / "icon.png")
print("ditulis:", out / "icon.ico")
