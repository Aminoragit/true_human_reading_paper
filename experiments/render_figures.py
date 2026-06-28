"""Render the dummy test pages and overlay each method's reading-order path (PIL).

Produces, into ../figures/:
  - exp_documents.png            : montage of the test documents actually used
  - exp_jagged_columns.png       : Global / XY-Cut / THR reading order on a degenerate page
  - exp_three_cards.png          : Global / XY-Cut / THR reading order on a clean multi-column page
  - exp_pdf_two_column.png       : the same on a clean 2-column PDF (THR's one shortfall, shown honestly)
"""
from __future__ import annotations

import math
import os

import run_eval as R
from PIL import Image, ImageDraw, ImageFont

FIG = R.HERE.parent / "figures"
GREEN, RED, GRAY, EDGE, FILL = (20, 150, 40), (210, 45, 45), (90, 90, 90), (120, 120, 120), (238, 242, 248)
_FONT_CACHE: dict[int, ImageFont.FreeTypeFont] = {}
_FONT_PATH = next((p for p in (
    "C:/Windows/Fonts/malgun.ttf", "C:/Windows/Fonts/malgunsl.ttf", "C:/Windows/Fonts/gulim.ttc",
) if os.path.exists(p)), None)


def font(size: int) -> ImageFont.FreeTypeFont:
    if size not in _FONT_CACHE:
        _FONT_CACHE[size] = ImageFont.truetype(_FONT_PATH, size) if _FONT_PATH else ImageFont.load_default()
    return _FONT_CACHE[size]


def _arrow(d: ImageDraw.ImageDraw, p0, p1, col) -> None:
    d.line([p0, p1], fill=col, width=3)
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    for a in (ang + math.radians(152), ang - math.radians(152)):
        d.line([p1, (p1[0] + 13 * math.cos(a), p1[1] + 13 * math.sin(a))], fill=col, width=3)


def render_panel(page: dict, order=None, gt=None, title: str = "", panel_w: int = 1000) -> Image.Image:
    W, H = float(page["width"]), float(page["height"])
    s = panel_w / W
    iw, ih, th = int(W * s), int(H * s), 48
    img = Image.new("RGB", (iw, ih + th), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, iw - 1, th - 1], fill=(243, 244, 247))
    d.text((12, 12), title, fill=(20, 20, 30), font=font(24))
    d.rectangle([0, 0, iw - 1, ih + th - 1], outline=(210, 210, 210), width=1)

    elem: dict[str, tuple] = {}
    for it in page.get("text_items", []) + page.get("image_items", []):
        l, t, r, b = (it["bbox"][0] * s, it["bbox"][1] * s + th, it["bbox"][2] * s, it["bbox"][3] * s + th)
        elem[str(it["id"])] = (l, t, r, b)
        is_img = it in page.get("image_items", [])
        d.rectangle([l, t, r, b], outline=EDGE, fill=(225, 225, 225) if is_img else FILL, width=2)
        txt = str(it.get("text") or it.get("description") or it["id"]).strip().replace("\n", " ")[:16]
        d.text((l + 6, t + 5), txt, fill=(55, 60, 70), font=font(15))

    if order is not None:
        seq = [e for e in order if e in elem]
        col = GREEN if (gt is not None and abs(R.metrics(order, gt)["tau"] - 1.0) < 1e-9) else RED
        cen = [((elem[e][0] + elem[e][2]) / 2, (elem[e][1] + elem[e][3]) / 2) for e in seq]
        for i in range(len(cen) - 1):
            _arrow(d, cen[i], cen[i + 1], col)
        for pos, e in enumerate(seq, 1):
            l, t, r, b = elem[e]
            bx, by = l + 15, t + 15
            d.ellipse([bx - 14, by - 14, bx + 14, by + 14], fill=col, outline="white", width=2)
            lab = str(pos)
            tb = d.textbbox((0, 0), lab, font=font(18))
            d.text((bx - (tb[2] - tb[0]) / 2, by - (tb[3] - tb[1]) / 2 - 2), lab, fill="white", font=font(18))
    return img


def compose(imgs, cols=None, gap=20, bg="white") -> Image.Image:
    cols = cols or len(imgs)
    rows = math.ceil(len(imgs) / cols)
    cw = max(i.width for i in imgs)
    ch = max(i.height for i in imgs)
    canvas = Image.new("RGB", (cols * cw + (cols + 1) * gap, rows * ch + (rows + 1) * gap), bg)
    for k, im in enumerate(imgs):
        rr, cc = divmod(k, cols)
        canvas.paste(im, (gap + cc * (cw + gap), gap + rr * (ch + gap)))
    return canvas


def comparison(spec_fn, panel_w=620):
    sp = spec_fn()
    page = R.build_page(sp)
    gt = {e["id"]: e["gt"] for e in sp["els"] if e["gt"] > 0}
    panels = []
    for label, fn in (("Global y->x", R.run_global_yx), ("Vanilla XY-Cut", R.run_xycut), ("THR", R.run_thr)):
        order = fn(page)
        tau = R.metrics(order, gt)["tau"]
        panels.append(render_panel(page, order=order, gt=gt, title=f"{label}  (τ={tau:.2f})", panel_w=panel_w))
    return compose(panels, cols=3)


def main() -> None:
    montage_specs = [s() for s in R.BENCHMARK]
    panels = [render_panel(R.build_page(sp), title=sp["name"], panel_w=430) for sp in montage_specs]
    compose(panels, cols=5).save(FIG / "exp_documents.png")
    comparison(R.scen_jagged_columns).save(FIG / "exp_jagged_columns.png")
    comparison(R.scen_three_cards).save(FIG / "exp_three_cards.png")
    comparison(R.scen_pdf_two_column).save(FIG / "exp_pdf_two_column.png")
    print("rendered:", *[p.name for p in sorted(FIG.glob("exp_*.png"))])


if __name__ == "__main__":
    main()
