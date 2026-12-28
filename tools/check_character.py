"""check_character.py — 툰 4컷을 캐릭터 기준 그림과 나란히 놓은 검수 시트를 만든다 (2026-12-28).

사용: python tools/check_character.py queue/daily/2026-12-29
  → 그 폴더에 _check.jpg 생성: 맨 위 = 하마 턴어라운드 + 키 기준표, 아래 = 1200-1~4.png (없으면 1200.png).
검수 항목은 docs/characters/CHARACTER-LOCK.md 4장.
"""
from __future__ import annotations
import sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
REFS = [ROOT / "docs/characters/02-hippo-turnaround.png", ROOT / "docs/characters/09-cast-size-lineup-v6.png"]
W = 1800


def fit(img: Image.Image, w: int) -> Image.Image:
    img = img.convert("RGB")
    return img.resize((w, round(img.height * w / img.width)))


def main(folder: str) -> Path:
    d = Path(folder)
    cuts = [d / f"1200-{i}.png" for i in range(1, 5)]
    cuts = [c for c in cuts if c.exists()] or [d / "1200.png"]
    if not cuts[0].exists():
        sys.exit(f"툰 이미지가 없음: {d}")
    refs = [fit(Image.open(p), W // 2) for p in REFS]
    ref_h = max(r.height for r in refs)
    cw = W // len(cuts) if len(cuts) > 1 else W
    cut_imgs = [fit(Image.open(c), cw) for c in cuts]
    cut_h = max(c.height for c in cut_imgs)
    sheet = Image.new("RGB", (W, ref_h + cut_h + 20), "white")
    for i, r in enumerate(refs):
        sheet.paste(r, (i * (W // 2), 0))
    for i, c in enumerate(cut_imgs):
        sheet.paste(c, (i * cw, ref_h + 20))
    out = d / "_check.jpg"
    sheet.save(out, quality=88)
    print(out)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
