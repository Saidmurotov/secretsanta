"""Instagram story uchun 1080x1920 rasm: o'yin nomi, byudjet, sana va QR kod.

Telegram'dan Instagram'ga to'g'ridan-to'g'ri joylash mumkin emas, shuning uchun rasm yuklab olinadi
va foydalanuvchi o'zi story'ga qo'yadi (Archa ham shunday qiladi).
"""

from __future__ import annotations

import io
import random
from pathlib import Path

import qrcode
from PIL import Image, ImageDraw, ImageFont

from i18n import t

FONT_DIR = Path(__file__).parent / "fonts"
WIDTH, HEIGHT = 1080, 1920
TOP = (27, 94, 59)      # to'q yashil
BOTTOM = (122, 31, 43)  # to'q qizil
WHITE = (255, 255, 255)
GOLD = (255, 214, 102)


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / name), size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        words = paragraph.split()
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if draw.textlength(candidate, font=font) <= max_width:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        lines.append(current)
    return lines or [""]


def _fit(draw: ImageDraw.ImageDraw, text: str, font, max_width: int, max_lines: int) -> list[str]:
    """Matnni max_lines qatorga sig'diradi; ortiqcha qism «…» bilan qisqartiriladi."""
    lines = _wrap(draw, text, font, max_width)
    if len(lines) <= max_lines:
        return lines
    lines = lines[:max_lines]
    last = lines[-1]
    while last and draw.textlength(last + "…", font=font) > max_width:
        last = last[:-1]
    lines[-1] = last.rstrip() + "…"
    return lines


def _gradient() -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), TOP)
    draw = ImageDraw.Draw(img)
    for y in range(HEIGHT):
        ratio = y / (HEIGHT - 1)
        color = tuple(int(TOP[i] + (BOTTOM[i] - TOP[i]) * ratio) for i in range(3))
        draw.line([(0, y), (WIDTH, y)], fill=color)
    return img


def _snow(img: Image.Image, seed: int = 7) -> None:
    """Qor zarralari: har doim bir xil joylashadi (tasodifiy emas, faqat ko'rinish uchun)."""
    rnd = random.Random(seed)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for _ in range(140):
        x, y = rnd.randrange(WIDTH), rnd.randrange(HEIGHT)
        r = rnd.choice((2, 3, 4, 6))
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, rnd.randint(40, 120)))
    img.paste(layer, (0, 0), layer)


def make_story_png(
    lang: str,
    title: str,
    budget: str | None,
    exchange_date: str | None,
    link: str,
    bot_username: str,
) -> bytes:
    img = _gradient()
    _snow(img)
    draw = ImageDraw.Draw(img)

    brand = _font("DejaVuSans-Bold.ttf", 64)
    title_font = _font("DejaVuSans-Bold.ttf", 96)
    label_font = _font("DejaVuSans.ttf", 42)
    value_font = _font("DejaVuSans-Bold.ttf", 50)
    cta_font = _font("DejaVuSans-Bold.ttf", 60)
    small_font = _font("DejaVuSans.ttf", 36)
    margin = 90
    content_w = WIDTH - 2 * margin

    # Yuqori qism: brend va o'yin nomi (ko'pi bilan 3 qator)
    y = 150
    draw.text((WIDTH / 2, y), "SECRET SANTA", font=brand, fill=GOLD, anchor="mt")
    y += 100
    for line in _fit(draw, title, title_font, content_w, max_lines=3):
        draw.text((WIDTH / 2, y), line, font=title_font, fill=WHITE, anchor="mt")
        y += 112

    # Ma'lumot kartochkasi
    y += 50
    rows = []
    if budget:
        rows.append((t(lang, "story_budget"), budget))
    if exchange_date:
        rows.append((t(lang, "story_date"), exchange_date))
    if rows:
        row_h = 140
        card_h = row_h * len(rows) + 30
        card = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(card).rounded_rectangle(
            [margin, y, WIDTH - margin, y + card_h], radius=40, fill=(255, 255, 255, 45)
        )
        img.paste(Image.alpha_composite(img.convert("RGBA"), card).convert("RGB"))
        draw = ImageDraw.Draw(img)
        ty = y + 26
        for label, value in rows:
            draw.text((margin + 50, ty), label.upper(), font=label_font, fill=GOLD)
            value_line = _fit(draw, value, value_font, content_w - 100, max_lines=1)[0]
            draw.text((margin + 50, ty + 56), value_line, font=value_font, fill=WHITE)
            ty += row_h
        y += card_h + 60
    else:
        y += 30

    # QR kod: oq fonda, o'rtada
    qr = qrcode.QRCode(border=2, box_size=10)
    qr.add_data(link)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    qr_size = 480
    qr_img = qr_img.resize((qr_size, qr_size), Image.LANCZOS)
    pad = 30
    box_x0 = (WIDTH - qr_size) // 2 - pad
    box_y0 = y
    draw.rounded_rectangle(
        [box_x0, box_y0, box_x0 + qr_size + 2 * pad, box_y0 + qr_size + 2 * pad],
        radius=44,
        fill=WHITE,
    )
    img.paste(qr_img, (box_x0 + pad, box_y0 + pad))
    y = box_y0 + qr_size + 2 * pad + 50

    # Chaqiriq va bot nomi
    draw.text((WIDTH / 2, y), t(lang, "story_join"), font=cta_font, fill=WHITE, anchor="mt")
    y += 76
    draw.text((WIDTH / 2, y), t(lang, "story_scan"), font=small_font, fill=GOLD, anchor="mt")
    draw.text((WIDTH / 2, HEIGHT - 120), f"@{bot_username}", font=small_font, fill=WHITE, anchor="mt")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
