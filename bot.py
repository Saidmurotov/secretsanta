"""Secret Santa Telegram boti (uz, ru, kk, en, ky).

Ishga tushirish:  BOT_TOKEN=<token> python bot.py
"""

import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand,
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
    User,
)

from db import Database
from game import FREE_PARTICIPANT_LIMIT, MIN_PARTICIPANTS, DrawError, make_pairs
from i18n import LANG_NAMES, SUPPORTED, pick_lang, t
from messages import (
    assignment_text,
    esc,
    game_created_text,
    join_link,
    privacy_text,
    progress_line,
    share_url,
    status_text,
)
from story import make_story_png

log = logging.getLogger("secret_santa")
router = Router(name="secret_santa")

MAX_TITLE_LEN = 80
MAX_FIELD_LEN = 60
MAX_WISH_LEN = 300
SKIP = "-"
PRO_PRICE_STARS = 50  # taklif: bitta o'yin uchun. Bozorda tekshiriladi.
COMMAND_NAMES = ("new", "wish", "my", "status", "draw", "pro", "privacy", "lang", "cancel")


class NewGame(StatesGroup):
    title = State()
    budget = State()
    exchange_date = State()


class WishInput(StatesGroup):
    text = State()


# --- til, foydalanuvchi, klaviaturalar --------------------------------------

def lang_of(db: Database, user_id: int) -> str:
    stored, tg = db.user_langs(user_id)
    return pick_lang(stored, tg)


def remember(db: Database, user: User) -> None:
    db.upsert_user(user.id, user.first_name, user.username, user.language_code)


def btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def url_btn(text: str, url: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, url=url)


def main_menu(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [btn(t(lang, "btn_new"), "new"), btn(t(lang, "btn_wish"), "wish")],
            [btn(t(lang, "btn_my"), "my"), btn(t(lang, "btn_lang"), "lang")],
            [btn(t(lang, "btn_privacy"), "privacy")],
        ]
    )


def language_menu() -> InlineKeyboardMarkup:
    rows = [
        [btn(LANG_NAMES[code], f"lang:{code}") for code in SUPPORTED[i : i + 2]]
        for i in range(0, len(SUPPORTED), 2)
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def share_kb(lang: str, link: str, game: dict) -> InlineKeyboardMarkup:
    url = share_url(link, game["title"], lang, game["budget"], game["exchange_date"])
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [url_btn(t(lang, "share_btn"), url)],
            [btn(t(lang, "story_btn"), f"story:{game['code']}")],
        ]
    )


def join_kb(lang: str, link: str, game: dict) -> InlineKeyboardMarkup:
    url = share_url(link, game["title"], lang, game["budget"], game["exchange_date"])
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [btn(t(lang, "btn_wish"), "wish"), btn(t(lang, "btn_skip"), "skip")],
            [url_btn(t(lang, "btn_share_join"), url)],
            [btn(t(lang, "story_btn"), f"story:{game['code']}")],
        ]
    )


def organizer_kb(lang: str, link: str, game: dict, ready: bool) -> InlineKeyboardMarkup:
    rows = []
    if ready and not game["drawn"]:
        rows.append([btn(t(lang, "btn_draw"), f"draw:{game['code']}")])
    url = share_url(link, game["title"], lang, game["budget"], game["exchange_date"])
    rows.append([url_btn(t(lang, "share_btn"), url)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cta_kb(lang: str, username: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[url_btn(t(lang, "cta_btn"), f"https://t.me/{username}?start=new")]]
    )


async def bot_username(bot: Bot) -> str:
    return (await bot.get_me()).username


# --- yordamchi amallar ------------------------------------------------------

async def own_game(message: Message, code: str | None, db: Database, lang: str) -> dict | None:
    """Tashkilotchining o'yinini topadi. Kod berilmagan bo'lsa, faol o'yin bitta bo'lsa o'shani oladi."""
    uid = message.from_user.id
    if code:
        game = db.get_game_by_code(code.strip())
        if game is None:
            await message.answer(t(lang, "no_such_code"))
            return None
        if game["organizer_id"] != uid:
            await message.answer(t(lang, "not_your_game"))
            return None
        return game

    games = db.open_games_of(uid)
    if not games:
        await message.answer(t(lang, "no_active_game"))
        return None
    if len(games) > 1:
        listing = "\n".join(f"• {esc(g['title'])}: <code>/status {g['code']}</code>" for g in games)
        await message.answer(t(lang, "multi_games", listing=listing))
        return None
    return games[0]


async def send_story(target: Message, db: Database, game: dict, lang: str) -> None:
    username = await bot_username(target.bot)
    png = await asyncio.to_thread(
        make_story_png,
        lang,
        game["title"],
        game["budget"],
        game["exchange_date"],
        join_link(username, game["code"]),
        username,
    )
    await target.answer_photo(
        photo=BufferedInputFile(png, filename="secret-santa-story.png"),
        caption=t(lang, "story_caption"),
    )


async def send_my(target: Message, db: Database, user_id: int) -> None:
    lang = lang_of(db, user_id)
    rows = db.assignments_for(user_id)
    if not rows:
        await target.answer(t(lang, "my_none"))
        return
    username = await bot_username(target.bot)
    for row in rows:
        await target.answer(
            assignment_text(
                lang,
                row["title"],
                row["budget"],
                row["exchange_date"],
                row["receiver_name"],
                row["receiver_wish"],
            ),
            reply_markup=cta_kb(lang, username),
        )


async def run_draw(target: Message, db: Database, game: dict, lang: str) -> None:
    """Qur'a tashlaydi va har bir ishtirokchiga shaxsiy xabar yuboradi."""
    if game["drawn"]:
        await target.answer(t(lang, "draw_already"))
        return
    participants = db.participants(game["id"])
    if len(participants) < MIN_PARTICIPANTS:
        await target.answer(t(lang, "draw_not_enough", min=MIN_PARTICIPANTS, count=len(participants)))
        return
    try:
        pairs = make_pairs([p["user_id"] for p in participants])
    except DrawError as exc:
        log.error("Qur'a xatosi: %s", exc)
        await target.answer(t(lang, "draw_not_enough", min=MIN_PARTICIPANTS, count=len(participants)))
        return
    db.save_draw(game["id"], pairs)

    username = await bot_username(target.bot)
    by_id = {p["user_id"]: p for p in participants}
    failed: list[str] = []
    for giver, receiver in pairs.items():
        giver_lang = lang_of(db, giver)
        target_person = by_id[receiver]
        try:
            await target.bot.send_message(
                giver,
                assignment_text(
                    giver_lang,
                    game["title"],
                    game["budget"],
                    game["exchange_date"],
                    target_person["first_name"],
                    target_person["wish"],
                ),
                reply_markup=cta_kb(giver_lang, username),
            )
        except TelegramAPIError as exc:
            log.warning("Xabar yetmadi (user %s): %s", giver, exc)
            failed.append(esc(by_id[giver]["first_name"]))

    sent = len(pairs) - len(failed)
    report = t(lang, "draw_done", sent=sent, total=len(pairs))
    if failed:
        report += t(lang, "draw_failed", names=", ".join(failed))
    await target.answer(report)


# --- qo'shilish va boshlash -------------------------------------------------

@router.message(CommandStart(deep_link=True))
async def start_with_link(
    message: Message, command: CommandObject, state: FSMContext, db: Database
) -> None:
    remember(db, message.from_user)
    lang = lang_of(db, message.from_user.id)
    payload = command.args or ""

    # Qur'adan keyingi tugma: "O'zingiz ham o'yin yarating"
    if payload == "new":
        await state.set_state(NewGame.title)
        await message.answer(t(lang, "ask_title"))
        return

    if not payload.startswith("j_"):
        await message.answer(t(lang, "welcome"), reply_markup=main_menu(lang))
        return

    code = payload[2:]
    game = db.get_game_by_code(code)
    if game is None:
        await message.answer(t(lang, "game_not_found"))
        return
    if game["drawn"]:
        await message.answer(t(lang, "join_drawn"))
        return

    uid = message.from_user.id
    is_new_member = not db.is_participant(game["id"], uid)
    if is_new_member and not game["pro"] and db.count_participants(game["id"]) >= FREE_PARTICIPANT_LIMIT:
        await message.answer(t(lang, "join_limit", title=esc(game["title"]), limit=FREE_PARTICIPANT_LIMIT))
        organizer_lang = lang_of(db, game["organizer_id"])
        try:
            await message.bot.send_message(
                game["organizer_id"],
                t(organizer_lang, "organizer_limit", name=esc(message.from_user.first_name), code=esc(code)),
            )
        except TelegramAPIError as exc:
            log.warning("Tashkilotchiga xabar yuborilmadi: %s", exc)
        return

    if not db.add_participant(game["id"], uid):
        await message.answer(t(lang, "join_already", title=esc(game["title"])))
        return

    count = db.count_participants(game["id"])
    username = await bot_username(message.bot)
    link = join_link(username, code)
    await message.answer(
        t(lang, "join_ok", title=esc(game["title"]), progress=progress_line(lang, count)),
        reply_markup=join_kb(lang, link, game),
    )
    await state.set_state(WishInput.text)

    organizer_lang = lang_of(db, game["organizer_id"])
    try:
        await message.bot.send_message(
            game["organizer_id"],
            t(
                organizer_lang,
                "organizer_joined",
                name=esc(message.from_user.first_name),
                progress=progress_line(organizer_lang, count),
            ),
            reply_markup=organizer_kb(organizer_lang, link, game, ready=count >= MIN_PARTICIPANTS),
        )
    except TelegramAPIError as exc:
        log.warning("Tashkilotchiga xabar yuborilmadi: %s", exc)


@router.message(CommandStart())
async def start(message: Message, db: Database) -> None:
    remember(db, message.from_user)
    lang = lang_of(db, message.from_user.id)
    await message.answer(t(lang, "welcome"), reply_markup=main_menu(lang))


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext, db: Database) -> None:
    await state.clear()
    await message.answer(t(lang_of(db, message.from_user.id), "cancelled"))


@router.message(Command("privacy"))
async def privacy(message: Message, db: Database) -> None:
    await message.answer(privacy_text(lang_of(db, message.from_user.id)))


@router.message(Command("lang"))
async def lang_command(message: Message, db: Database) -> None:
    remember(db, message.from_user)
    await message.answer(t(lang_of(db, message.from_user.id), "lang_choose"), reply_markup=language_menu())


# --- tugmalar (menyu) -------------------------------------------------------

@router.callback_query(F.data == "new")
async def cb_new(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    remember(db, callback.from_user)
    await state.set_state(NewGame.title)
    await callback.message.answer(t(lang_of(db, callback.from_user.id), "ask_title"))
    await callback.answer()


@router.callback_query(F.data == "wish")
async def cb_wish(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await state.set_state(WishInput.text)
    await callback.message.answer(t(lang_of(db, callback.from_user.id), "wish_prompt"))
    await callback.answer()


@router.callback_query(F.data == "skip")
async def cb_skip(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await state.clear()
    await callback.message.answer(t(lang_of(db, callback.from_user.id), "wish_later"))
    await callback.answer()


@router.callback_query(F.data == "my")
async def cb_my(callback: CallbackQuery, db: Database) -> None:
    await send_my(callback.message, db, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "privacy")
async def cb_privacy(callback: CallbackQuery, db: Database) -> None:
    await callback.message.answer(privacy_text(lang_of(db, callback.from_user.id)))
    await callback.answer()


@router.callback_query(F.data == "lang")
async def cb_lang(callback: CallbackQuery, db: Database) -> None:
    lang = lang_of(db, callback.from_user.id)
    await callback.message.answer(t(lang, "lang_choose"), reply_markup=language_menu())
    await callback.answer()


@router.callback_query(F.data.startswith("lang:"))
async def cb_set_lang(callback: CallbackQuery, db: Database) -> None:
    code = callback.data.split(":", 1)[1]
    if code not in SUPPORTED:
        await callback.answer()
        return
    db.set_lang(callback.from_user.id, code)
    await callback.message.answer(t(code, "lang_set", name=LANG_NAMES[code]))
    await callback.answer()


@router.callback_query(F.data.startswith("story:"))
async def cb_story(callback: CallbackQuery, db: Database) -> None:
    code = callback.data.split(":", 1)[1]
    lang = lang_of(db, callback.from_user.id)
    game = db.get_game_by_code(code)
    uid = callback.from_user.id
    if game is None or (game["organizer_id"] != uid and not db.is_participant(game["id"], uid)):
        await callback.message.answer(t(lang, "not_your_game"))
    else:
        await send_story(callback.message, db, game, lang)
    await callback.answer()


@router.callback_query(F.data.startswith("draw:"))
async def cb_draw(callback: CallbackQuery, db: Database) -> None:
    code = callback.data.split(":", 1)[1]
    lang = lang_of(db, callback.from_user.id)
    game = db.get_game_by_code(code)
    if game is None or game["organizer_id"] != callback.from_user.id:
        await callback.message.answer(t(lang, "not_your_game"))
    else:
        await run_draw(callback.message, db, game, lang)
    await callback.answer()


# --- yangi o'yin (FSM) ------------------------------------------------------

@router.message(Command("new"))
async def new_game(message: Message, state: FSMContext, db: Database) -> None:
    remember(db, message.from_user)
    await state.set_state(NewGame.title)
    await message.answer(t(lang_of(db, message.from_user.id), "ask_title"))


@router.message(NewGame.title, F.text, ~F.text.startswith("/"))
async def got_title(message: Message, state: FSMContext, db: Database) -> None:
    lang = lang_of(db, message.from_user.id)
    title = message.text.strip()[:MAX_TITLE_LEN]
    if not title:
        await message.answer(t(lang, "title_empty"))
        return
    await state.update_data(title=title)
    await state.set_state(NewGame.budget)
    await message.answer(t(lang, "ask_budget"))


@router.message(NewGame.budget, F.text, ~F.text.startswith("/"))
async def got_budget(message: Message, state: FSMContext, db: Database) -> None:
    text = message.text.strip()
    await state.update_data(budget=None if text == SKIP else text[:MAX_FIELD_LEN])
    await state.set_state(NewGame.exchange_date)
    await message.answer(t(lang_of(db, message.from_user.id), "ask_date"))


@router.message(NewGame.exchange_date, F.text, ~F.text.startswith("/"))
async def got_date(message: Message, state: FSMContext, db: Database) -> None:
    lang = lang_of(db, message.from_user.id)
    data = await state.get_data()
    text = message.text.strip()
    exchange_date = None if text == SKIP else text[:MAX_FIELD_LEN]

    game = db.create_game(message.from_user.id, data["title"], data.get("budget"), exchange_date)
    db.add_participant(game["id"], message.from_user.id)
    await state.clear()

    username = await bot_username(message.bot)
    link = join_link(username, game["code"])
    full_game = db.get_game_by_code(game["code"])
    await message.answer(
        game_created_text(lang, data["title"], link, game["code"]),
        reply_markup=share_kb(lang, link, full_game),
    )


# --- wishlist kiritish (FSM) ------------------------------------------------

@router.message(WishInput.text, F.text, ~F.text.startswith("/"))
async def got_wish_text(message: Message, state: FSMContext, db: Database) -> None:
    lang = lang_of(db, message.from_user.id)
    text = message.text.strip()
    if len(text) > MAX_WISH_LEN:
        await message.answer(t(lang, "wish_too_long", max=MAX_WISH_LEN))
        return
    db.set_wish(message.from_user.id, text)
    await state.clear()
    await message.answer(t(lang, "wish_saved"))


# --- tashkilotchi buyruqlari ------------------------------------------------

@router.message(Command("status"))
async def status(message: Message, command: CommandObject, db: Database) -> None:
    remember(db, message.from_user)
    lang = lang_of(db, message.from_user.id)
    game = await own_game(message, command.args, db, lang)
    if game is None:
        return
    markup = None
    if not game["drawn"]:
        username = await bot_username(message.bot)
        markup = share_kb(lang, join_link(username, game["code"]), game)
    await message.answer(status_text(lang, game, db.participants(game["id"])), reply_markup=markup)


@router.message(Command("draw"))
async def draw(message: Message, command: CommandObject, db: Database) -> None:
    remember(db, message.from_user)
    lang = lang_of(db, message.from_user.id)
    game = await own_game(message, command.args, db, lang)
    if game is None:
        return
    await run_draw(message, db, game, lang)


@router.message(Command("story"))
async def story(message: Message, command: CommandObject, db: Database) -> None:
    remember(db, message.from_user)
    lang = lang_of(db, message.from_user.id)
    game = await own_game(message, command.args, db, lang)
    if game is None:
        return
    await send_story(message, db, game, lang)


@router.message(Command("pro"))
async def pro(message: Message, command: CommandObject, db: Database) -> None:
    """Tashkilotchi o'yinni Pro qiladi: bitta o'yin uchun Telegram Stars (XTR) bilan to'lanadi."""
    remember(db, message.from_user)
    lang = lang_of(db, message.from_user.id)
    game = await own_game(message, command.args, db, lang)
    if game is None:
        return
    if game["pro"]:
        await message.answer(t(lang, "pro_already"))
        return
    if game["drawn"]:
        await message.answer(t(lang, "pro_not_needed"))
        return

    await message.answer_invoice(
        title=t(lang, "pro_title", title=game["title"])[:32],
        description=t(lang, "pro_desc", title=game["title"], limit=FREE_PARTICIPANT_LIMIT)[:255],
        payload=f"pro:{game['id']}",
        currency="XTR",  # raqamli mahsulot: faqat Telegram Stars, provider_token kerak emas
        prices=[LabeledPrice(label=t(lang, "pro_label"), amount=PRO_PRICE_STARS)],
    )


def game_id_from_payload(payload: str | None) -> int | None:
    kind, _, raw = (payload or "").partition(":")
    if kind != "pro" or not raw.isdigit():
        return None
    return int(raw)


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery, db: Database) -> None:
    """To'lovni tasdiqlashdan oldin: o'yin hali mavjudligini va to'lovchi tashkilotchi ekanini tekshiradi."""
    lang = lang_of(db, query.from_user.id)
    game_id = game_id_from_payload(query.invoice_payload)
    game = db.get_game(game_id) if game_id is not None else None
    if game is None or game["organizer_id"] != query.from_user.id:
        await query.answer(ok=False, error_message=t(lang, "pro_pre_expired"))
    elif game["pro"] or game["drawn"]:
        await query.answer(ok=False, error_message=t(lang, "pro_pre_notneeded"))
    else:
        await query.answer(ok=True)


@router.message(F.successful_payment)
async def paid(message: Message, db: Database) -> None:
    lang = lang_of(db, message.from_user.id)
    payment = message.successful_payment
    game_id = game_id_from_payload(payment.invoice_payload)
    if game_id is None:
        log.error("Noma'lum to'lov payload: %s", payment.invoice_payload)
        await message.answer(t(lang, "pro_invalid"))
        return
    db.record_pro_payment(
        game_id, message.from_user.id, payment.telegram_payment_charge_id, payment.total_amount
    )
    await message.answer(t(lang, "pro_paid", limit=FREE_PARTICIPANT_LIMIT))


# --- ishtirokchi buyruqlari -------------------------------------------------

@router.message(Command("wish"))
async def wish(message: Message, command: CommandObject, db: Database) -> None:
    remember(db, message.from_user)
    lang = lang_of(db, message.from_user.id)
    text = (command.args or "").strip()
    if not text:
        current = db.get_wish(message.from_user.id)
        await message.answer(t(lang, "wish_current", current=esc(current) if current else t(lang, "wish_none")))
        return
    if len(text) > MAX_WISH_LEN:
        await message.answer(t(lang, "wish_too_long", max=MAX_WISH_LEN))
        return
    db.set_wish(message.from_user.id, text)
    await message.answer(t(lang, "wish_saved"))


@router.message(Command("my"))
async def my(message: Message, db: Database) -> None:
    remember(db, message.from_user)
    await send_my(message, db, message.from_user.id)


# --- ishga tushirish --------------------------------------------------------

def commands_for(lang: str) -> list[BotCommand]:
    return [BotCommand(command=name, description=t(lang, f"cmd_{name}")) for name in COMMAND_NAMES]


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    token = os.environ.get("BOT_TOKEN")
    if not token:
        raise SystemExit("BOT_TOKEN muhit o'zgaruvchisi kerak")

    db = Database(os.environ.get("DB_PATH", "santa.db"))
    bot = Bot(token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    # Buyruqlar menyusi har bir til uchun alohida; noma'lum tillar uchun ingliz tili.
    for code in SUPPORTED:
        await bot.set_my_commands(commands_for(code), language_code=code)
    await bot.set_my_commands(commands_for("en"))

    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    await dp.start_polling(bot, db=db)


if __name__ == "__main__":
    asyncio.run(main())
