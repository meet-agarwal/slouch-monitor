"""Generate packaging/app.ico (a simple green posture dot) so no binary asset is committed."""
from pathlib import Path

from PIL import Image, ImageDraw

img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.ellipse((16, 16, 240, 240), fill="#2e9e4f")
d.rounded_rectangle((108, 60, 148, 200), radius=18, fill="white")   # upright spine
img.save(Path(__file__).with_name("app.ico"), sizes=[(256, 256), (64, 64), (32, 32), (16, 16)])
