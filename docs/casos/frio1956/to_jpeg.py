"""Converte as figuras em JPEG (a exportação do documento para PDF deixa cair PNG grandes)."""
import sys
from pathlib import Path
from PIL import Image
D = Path(__file__).resolve().parent / "figuras"
for p in sorted(D.glob("f*.png")):
    im = Image.open(p).convert("RGB")
    if im.width > 2000:
        im = im.resize((2000, round(im.height * 2000 / im.width)), Image.LANCZOS)
    q = D / (p.stem + ".jpg")
    im.save(q, quality=86, optimize=True)
    print(q.name, round(q.stat().st_size / 1e6, 2), "MB")
