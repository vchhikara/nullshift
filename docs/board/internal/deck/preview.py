"""Approximate slide preview and text-fit check. Fonts: Liberation Sans (wider than Calibri) and
Liberation Serif x1.08 (stand-in for Cambria). Charts and tables are drawn as simple blocks."""
import sys
from pptx import Presentation
from pptx.util import Emu
from pptx.enum.shapes import MSO_SHAPE_TYPE
from PIL import Image, ImageDraw, ImageFont

PX = 100  # pixels per inch
F = "/usr/share/fonts/truetype/liberation/"


def font(name, size, bold):
    serif = "Cambria" in (name or "")
    base = "LiberationSerif" if serif else "LiberationSans"
    f = ImageFont.truetype(F + f"{base}-{'Bold' if bold else 'Regular'}.ttf", int(round(size * PX / 72)))
    return f, (1.08 if serif else 1.0)


def wrap(draw, text, f, k, width):
    lines, cur = [], ""
    for w in text.split(" "):
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=f) * k <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def color(run_or_font, default=(0, 0, 0)):
    try:
        c = run_or_font.color.rgb
        return (c[0], c[1], c[2])
    except Exception:
        return default


prs = Presentation(sys.argv[1])
outp = sys.argv[2]
W, H = prs.slide_width / 914400, prs.slide_height / 914400
problems = 0
for n, slide in enumerate(prs.slides, 1):
    img = Image.new("RGB", (int(W * PX), int(H * PX)), (255, 255, 255))
    d = ImageDraw.Draw(img)
    try:
        bg = slide.background.fill.fore_color.rgb
    except Exception:
        bg = None
    lay = slide.slide_layout
    import io
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
    rid = lay._element.xpath(".//p:bg//a:blip/@r:embed")
    if rid:
        bgimg = Image.open(io.BytesIO(lay.part.related_part(rid[0]).blob)).convert("RGB").resize(img.size)
        img.paste(bgimg, (0, 0))
        d = ImageDraw.Draw(img)
    items = list(lay.shapes) + list(slide.shapes)
    for sh in items:
        x, y, w, h = [v / 914400 * PX for v in (sh.left or 0, sh.top or 0, sh.width or 0, sh.height or 0)]
        if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
            pic = Image.open(io.BytesIO(sh.image.blob)).convert("RGBA").resize((max(1, int(w)), max(1, int(h))))
            img.paste(pic, (int(x), int(y)), pic)
            d = ImageDraw.Draw(img)
            continue
        if getattr(sh, "has_chart", False) and sh.has_chart:
            d.rectangle([x, y, x + w, y + h], outline=(120, 120, 120), width=2)
            d.text((x + 6, y + 6), "[chart]", fill=(90, 90, 90))
            continue
        if getattr(sh, "has_table", False) and sh.has_table:
            tb = sh.table
            d.rectangle([x, y, x + w, y + h], outline=(120, 120, 120), width=2)
            cy = y
            for r in tb.rows:
                rh = r.height / 914400 * PX
                cx = x
                for ci, c in enumerate(r.cells):
                    cw = tb.columns[ci].width / 914400 * PX
                    txt = c.text_frame.text
                    f, k = font("Calibri", 15, False)
                    need = len(wrap(d, txt, f, k, cw - 24)) * 15 * 1.2 * PX / 72
                    if need + 10 > rh:
                        rh = need + 10
                    d.rectangle([cx, cy, cx + cw, cy + rh], outline=(180, 180, 180))
                    for i, ln in enumerate(wrap(d, txt, f, k, cw - 24)):
                        d.text((cx + 12, cy + 7 + i * 15 * 1.2 * PX / 72), ln, font=f, fill=(20, 30, 40))
                    cx += cw
                cy += rh
            if cy - y > h + 5 and y + (cy - y) > H * PX - 0.55 * PX:
                print(f"slide {n}: table bottom at {(cy) / PX:.2f} in, footer zone starts 6.95 in")
                problems += 1
            continue
        try:
            fill = sh.fill
            if fill.type == 1:
                c = fill.fore_color.rgb
                alpha = 255
                av = sh._element.spPr.xpath("./a:solidFill//a:alpha/@val")
                if av:
                    alpha = int(int(av[0]) / 100000 * 255)
                ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
                od = ImageDraw.Draw(ov)
                st = str(getattr(sh, "auto_shape_type", ""))
                col = (c[0], c[1], c[2], alpha)
                if "OVAL" in st:
                    od.ellipse([x, y, x + w, y + h], fill=col)
                elif "ROUNDED" in st:
                    rad = sh.adjustments[0] * min(w, h) if len(sh.adjustments) else 8
                    od.rounded_rectangle([x, y, x + w, y + h], radius=rad, fill=col)
                else:
                    od.rectangle([x, y, x + w, y + h], fill=col)
                img.paste(Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB"))
                d = ImageDraw.Draw(img)
        except Exception:
            pass
        if not sh.has_text_frame or not sh.text_frame.text.strip():
            continue
        tf = sh.text_frame
        cursor = y
        bullet_w = 0
        for p in tf.paragraphs:
            runs = p.runs
            if not runs:
                continue
            r0 = runs[0]
            size = r0.font.size.pt if r0.font.size else 18
            f, k = font(r0.font.name, size, bool(r0.font.bold))
            text = "".join(r.text for r in runs)
            ind = 0.28 * PX if p._p.pPr is not None and p._p.pPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}buChar") is not None else 0
            lines = wrap(d, text, f, k, w - ind)
            col = color(r0.font, (20, 30, 40))
            for ln in lines:
                d.text((x + ind, cursor), ln, font=f, fill=col)
                cursor += size * 1.2 * PX / 72
            sa = p.space_after.pt if p.space_after is not None else 0
            cursor += sa * PX / 72
        used = cursor - y
        if used > h + 4 and h > 0:
            print(f"slide {n}: text overflows its box by {(used - h) / PX:.2f} in: {tf.text[:50]!r}")
            problems += 1
        if y + max(used, h) > (H - 0.1) * PX:
            print(f"slide {n}: text reaches slide bottom: {tf.text[:40]!r}")
            problems += 1
    img.save(f"{outp}-{n:02d}.png")
print("problems:", problems)
