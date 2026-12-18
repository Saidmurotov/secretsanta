"""Foydalanuvchiga yuboriladigan matnlar (5 tilda). Telegram kutubxonasiga bog'liq emas."""

from __future__ import annotations

import html
from urllib.parse import quote

from game import FREE_PARTICIPANT_LIMIT, MIN_PARTICIPANTS
from i18n import t

# Maxfiylik siyosatida ko'rsatiladigan aloqa. Bot egasi o'z username'ini shu yerga yozadi, masalan "@sizning_username".
SUPPORT_CONTACT = ""


def esc(value: object) -> str:
    return html.escape("" if value is None else str(value))


def progress_bar(count: int) -> str:
    target = min(max(MIN_PARTICIPANTS, count), 10)
    filled = min(count, 10)
    return "▓" * filled + "░" * (target - filled)


def progress_line(lang: str, count: int) -> str:
    bar = progress_bar(count)
    if count >= MIN_PARTICIPANTS:
        text = t(lang, "progress_ready", count=count)
    else:
        text = t(lang, "progress_need", count=count, min=MIN_PARTICIPANTS, need=MIN_PARTICIPANTS - count)
    return f"{bar}\n{text}"


def privacy_text(lang: str) -> str:
    if SUPPORT_CONTACT:
        contact = t(lang, "privacy_contact", contact=esc(SUPPORT_CONTACT))
    else:
        contact = t(lang, "privacy_no_contact")
    return t(lang, "privacy", contact=contact)


def join_link(username: str, code: str) -> str:
    return f"https://t.me/{username}?start=j_{code}"


def share_url(link: str, title: str, lang: str, budget: str | None = None, exchange_date: str | None = None) -> str:
    """Telegram'ning ulashish oynasini ochadi. Matnda sarlavha, byudjet va sana bo'ladi."""
    lines = [f"🎄 «{title}» — {t(lang, 'share_tagline')}"]
    if budget:
        lines.append(f"💰 {t(lang, 'st_budget')}: {budget}")
    if exchange_date:
        lines.append(f"📅 {t(lang, 'st_date')}: {exchange_date}")
    lines.append(t(lang, "share_join"))
    text = "\n".join(lines)
    return f"https://t.me/share/url?url={quote(link, safe='')}&text={quote(text, safe='')}"


def game_created_text(lang: str, title: str, link: str, code: str) -> str:
    return t(
        lang,
        "game_created",
        title=esc(title),
        link=esc(link),
        min=MIN_PARTICIPANTS,
        code=esc(code),
    )


def status_text(lang: str, game: dict, participants: list[dict]) -> str:
    wished = sum(1 for p in participants if p["wish"])
    lines = [
        f"<b>{esc(game['title'])}</b>",
        f"{t(lang, 'st_budget')}: {esc(game['budget']) or '—'}",
        f"{t(lang, 'st_date')}: {esc(game['exchange_date']) or '—'}",
        t(lang, "st_participants", count=len(participants), wished=wished),
    ]
    if not game.get("pro"):
        lines.append(t(lang, "st_limit", limit=FREE_PARTICIPANT_LIMIT, code=esc(game["code"])))
    lines.append("")
    lines.append(progress_line(lang, len(participants)))
    lines.append("")
    for p in participants:
        mark = "✅" if p["wish"] else "⏳"
        lines.append(f"{mark} {esc(p['first_name'])}")
    lines.append("")
    if game["drawn"]:
        lines.append(t(lang, "st_drawn"))
    else:
        lines.append(t(lang, "st_draw_hint", code=esc(game["code"]), min=MIN_PARTICIPANTS))
    return "\n".join(lines)


def assignment_text(
    lang: str,
    title: str,
    budget: str | None,
    exchange_date: str | None,
    receiver_name: str,
    receiver_wish: str | None,
) -> str:
    lines = [
        f"🎁 <b>{esc(title)}</b>",
        "",
        t(lang, "assign_for", name=esc(receiver_name)),
    ]
    if budget:
        lines.append(t(lang, "assign_budget", budget=esc(budget)))
    if exchange_date:
        lines.append(t(lang, "assign_date", date=esc(exchange_date)))
    wish = esc(receiver_wish) if receiver_wish else t(lang, "wish_empty")
    lines += ["", t(lang, "assign_wish", wish=wish), "", t(lang, "assign_secret")]
    return "\n".join(lines)
