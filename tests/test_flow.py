"""Butun oqimni Telegram'siz tekshiradi: yaratish, qo'shilish, wishlist, qur'a, /my, Pro to'lovi."""

import asyncio
import re
from urllib.parse import quote

from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Update, User

import bot as bot_module
from db import Database

NAMES = {1: "Ali", 2: "Vali", 3: "Gul", 4: "Dil"}


class FakeSession(BaseSession):
    """Haqiqiy tarmoqqa chiqmaydi. Yuborilgan xabarlar va chaqiruvlarni yig'adi."""

    def __init__(self):
        super().__init__()
        self.sent = []
        self.invoices = []
        self.photos = []
        self.calls = []

    async def make_request(self, bot, method, timeout=None):
        kind = type(method).__name__
        self.calls.append(method)
        if kind == "SendMessage":
            self.sent.append(method)
            return None
        if kind == "SendInvoice":
            self.invoices.append(method)
            return None
        if kind == "SendPhoto":
            self.photos.append(method)
            return None
        if kind == "GetMe":
            return User(id=999, is_bot=True, first_name="Santa", username="santa_test_bot")
        return True

    async def close(self):
        pass

    async def stream_content(self, *args, **kwargs):
        raise NotImplementedError


# Router bir marta biriktiriladi, shuning uchun Dispatcher modul darajasida bitta.
_DISPATCHER = Dispatcher(storage=MemoryStorage())
_DISPATCHER.include_router(bot_module.router)


def _user(uid: int, tg_lang: str | None = None) -> dict:
    user = {"id": uid, "is_bot": False, "first_name": NAMES.get(uid, "X")}
    if tg_lang:
        user["language_code"] = tg_lang
    return user


class Harness:
    def __init__(self, path):
        self.session = FakeSession()
        self.bot = Bot(token="123:TEST", session=self.session)
        self.db = Database(str(path))
        self.dp = _DISPATCHER
        self.counter = 0

    def _next(self) -> int:
        self.counter += 1
        return self.counter

    async def _feed(self, update: Update) -> list:
        before = len(self.session.sent)
        await self.dp.feed_update(self.bot, update, db=self.db)
        return self.session.sent[before:]

    async def say(self, uid, text, tg_lang=None):
        """Foydalanuvchi xabar yuboradi, shu zarbda bot yuborgan xabarlar qaytadi."""
        n = self._next()
        entities = []
        if text.startswith("/"):
            entities = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
        update = Update.model_validate(
            {
                "update_id": n,
                "message": {
                    "message_id": n,
                    "date": 1700000000,
                    "chat": {"id": uid, "type": "private", "first_name": NAMES.get(uid, "X")},
                    "from": _user(uid, tg_lang),
                    "text": text,
                    "entities": entities,
                },
            }
        )
        return await self._feed(update)

    async def click(self, uid, data):
        """Inline tugma bosilishi (callback_query). Javob xabarlari qaytadi."""
        n = self._next()
        update = Update.model_validate(
            {
                "update_id": n,
                "callback_query": {
                    "id": f"cb{n}",
                    "from": _user(uid),
                    "chat_instance": "ci",
                    "data": data,
                    "message": {
                        "message_id": n,
                        "date": 1700000000,
                        "chat": {"id": uid, "type": "private", "first_name": NAMES.get(uid, "X")},
                        "from": {"id": 999, "is_bot": True, "first_name": "Santa", "username": "santa_test_bot"},
                        "text": "menu",
                    },
                },
            }
        )
        return await self._feed(update)

    async def pay(self, uid, payload, charge_id):
        """Telegram Stars to'lovi muvaffaqiyatli o'tgandan keyingi xabar."""
        n = self._next()
        update = Update.model_validate(
            {
                "update_id": n,
                "message": {
                    "message_id": n,
                    "date": 1700000000,
                    "chat": {"id": uid, "type": "private", "first_name": NAMES.get(uid, "X")},
                    "from": _user(uid),
                    "successful_payment": {
                        "currency": "XTR",
                        "total_amount": 50,
                        "invoice_payload": payload,
                        "telegram_payment_charge_id": charge_id,
                        "provider_payment_charge_id": charge_id,
                    },
                },
            }
        )
        return await self._feed(update)

    async def pre_checkout(self, uid, payload) -> bool:
        """Pre-checkout so'rovi. Bot tasdiqlagan yoki rad etganini qaytaradi."""
        n = self._next()
        update = Update.model_validate(
            {
                "update_id": n,
                "pre_checkout_query": {
                    "id": f"pcq{n}",
                    "from": _user(uid),
                    "currency": "XTR",
                    "total_amount": 50,
                    "invoice_payload": payload,
                },
            }
        )
        before = len(self.session.calls)
        await self.dp.feed_update(self.bot, update, db=self.db)
        answers = [c for c in self.session.calls[before:] if type(c).__name__ == "AnswerPreCheckoutQuery"]
        return answers[-1].ok


def _code_from(created) -> str:
    return re.search(r"start=j_([0-9a-f]+)", created[-1].text).group(1)


def test_full_game_flow(tmp_path):
    async def scenario():
        h = Harness(tmp_path / "flow.db")

        await h.say(1, "/new")
        await h.say(1, "Ofis Yangi yil")
        await h.say(1, "100 000 so'm")
        created = await h.say(1, "-")
        code = _code_from(created)

        for uid in (2, 3, 4):
            await h.say(uid, f"/start j_{code}")
        assert len(h.db.participants(h.db.get_game_by_code(code)["id"])) == 4

        await h.say(2, "/wish kitob")
        status = await h.say(1, "/status")
        assert "Ishtirokchilar: 4" in status[-1].text
        assert "wishlist yozganlar: 1" in status[-1].text

        draw_out = await h.say(1, "/draw")
        dms = [m for m in draw_out if "Siz uchun sovg'a tayyorlaysiz" in m.text]
        assert sorted(m.chat_id for m in dms) == [1, 2, 3, 4]
        assert any("Xabar yuborildi: 4/4" in m.text for m in draw_out)

        # hech kim o'ziga tushmagan
        for m in dms:
            giver = m.chat_id
            receiver_name = re.search(r"<b>([^<]+)</b>", m.text.split("\n")[2]).group(1)
            assert receiver_name != NAMES[giver]

        # wish qabul qiluvchi uchun ko'rinadi
        receiver_of_2 = next(m for m in dms if "Vali" in m.text)
        assert "kitob" in receiver_of_2.text

        my_out = await h.say(2, "/my")
        assert "Siz uchun sovg'a tayyorlaysiz" in my_out[-1].text

        late = await h.say(3, f"/start j_{code}")
        assert "allaqachon tashlangan" in late[-1].text

        again = await h.say(1, "/draw")
        assert "Sizda faol o'yin yo'q" in again[-1].text

    asyncio.run(scenario())


def test_draw_needs_three_people(tmp_path):
    async def scenario():
        h = Harness(tmp_path / "small.db")
        await h.say(1, "/new")
        await h.say(1, "Kichik")
        await h.say(1, "-")
        created = await h.say(1, "-")
        code = _code_from(created)
        await h.say(2, f"/start j_{code}")

        out = await h.say(1, "/draw")
        assert "Kamida 3" in out[-1].text or "Qur'a tashlab bo'lmadi" in out[-1].text
        assert h.db.get_game_by_code(code)["drawn"] == 0

    asyncio.run(scenario())


def test_share_button_and_cta_after_draw(tmp_path):
    async def scenario():
        h = Harness(tmp_path / "cta.db")
        await h.say(1, "/new")
        await h.say(1, "Tugma")
        await h.say(1, "-")
        created = await h.say(1, "-")
        code = _code_from(created)

        share = created[-1].reply_markup.inline_keyboard[0][0].url
        assert share.startswith("https://t.me/share/url?url=")
        assert quote(f"https://t.me/santa_test_bot?start=j_{code}", safe="") in share

        for uid in (2, 3):
            await h.say(uid, f"/start j_{code}")
        status = await h.say(1, "/status")
        assert status[-1].reply_markup is not None  # o'yin hali tashlanmagan

        draw_out = await h.say(1, "/draw")
        dms = [m for m in draw_out if "Siz uchun sovg'a tayyorlaysiz" in m.text]
        assert len(dms) == 3
        for m in dms:
            assert m.reply_markup.inline_keyboard[0][0].url == "https://t.me/santa_test_bot?start=new"

        # o'yin tashlangandan keyin ulashish tugmasi yo'q
        status_after = await h.say(1, f"/status {code}")
        assert "Qur'a tashlangan." in status_after[-1].text
        assert status_after[-1].reply_markup is None

    asyncio.run(scenario())


def test_privacy_command(tmp_path):
    async def scenario():
        h = Harness(tmp_path / "privacy.db")
        out = await h.say(1, "/privacy")
        assert "Maxfiylik siyosati" in out[-1].text

    asyncio.run(scenario())


def test_new_deep_link_starts_game_creation(tmp_path):
    async def scenario():
        h = Harness(tmp_path / "newlink.db")
        out = await h.say(2, "/start new")
        assert "O'yin nomini yozing" in out[-1].text

    asyncio.run(scenario())


def test_free_limit_and_pro_payment(tmp_path):
    async def scenario():
        h = Harness(tmp_path / "pro.db")
        await h.say(1, "/new")
        await h.say(1, "Katta o'yin")
        await h.say(1, "-")
        created = await h.say(1, "-")
        code = _code_from(created)
        game_id = h.db.get_game_by_code(code)["id"]

        # tashkilotchi bilan birga 15 kishi: bepul limit to'ldi
        for uid in range(100, 114):
            h.db.upsert_user(uid, f"U{uid}", None)
            h.db.add_participant(game_id, uid)
        assert h.db.count_participants(game_id) == 15

        refused = await h.say(50, f"/start j_{code}")
        assert any("bepul limit" in m.text for m in refused)
        assert not h.db.is_participant(game_id, 50)

        # Pro hisob-faktura yuboradi: Stars (XTR), provider_token yo'q
        await h.say(1, "/pro")
        invoice = h.session.invoices[-1]
        assert invoice.currency == "XTR"
        assert invoice.payload == f"pro:{game_id}"
        assert invoice.provider_token is None

        # faqat tashkilotchi to'lovni tasdiqlay oladi
        assert await h.pre_checkout(1, f"pro:{game_id}") is True
        assert await h.pre_checkout(2, f"pro:{game_id}") is False

        reply = await h.pay(1, f"pro:{game_id}", "charge-1")
        assert "Pro yoqildi" in reply[-1].text
        assert h.db.get_game(game_id)["pro"] == 1

        # takroriy to'lov xabari xato bermaydi va o'yinni o'zgartirmaydi
        await h.pay(1, f"pro:{game_id}", "charge-1")
        assert h.db.get_game(game_id)["pro"] == 1

        # Pro yoqilgach, limitdan o'tib qo'shilish mumkin
        ok = await h.say(50, f"/start j_{code}")
        assert any("qo'shildingiz" in m.text for m in ok)
        assert h.db.count_participants(game_id) == 16

        # Pro allaqachon yoqilgan: yana to'lov so'ralmaydi
        assert await h.pre_checkout(1, f"pro:{game_id}") is False
        again = await h.say(1, "/pro")
        assert "allaqachon yoqilgan" in again[-1].text

    asyncio.run(scenario())


def test_join_asks_for_wish_and_saves_plain_text(tmp_path):
    async def scenario():
        h = Harness(tmp_path / "wish.db")
        await h.say(1, "/new")
        await h.say(1, "Wish")
        await h.say(1, "-")
        code = _code_from(await h.say(1, "-"))

        out = await h.say(2, f"/start j_{code}")
        to_joiner = [m for m in out if m.chat_id == 2]
        to_organizer = [m for m in out if m.chat_id == 1]
        assert "qo'shildingiz" in to_joiner[-1].text
        assert "2 / 3" in to_joiner[-1].text  # progress qatori
        assert "Vali qo'shildi" in to_organizer[-1].text
        # tashkilotchiga tugmalar: qur'a hali tayyor emas (2 < 3), faqat ulashish
        rows = to_organizer[-1].reply_markup.inline_keyboard
        assert len(rows) == 1 and rows[0][0].url.startswith("https://t.me/share/url")
        # Qo'shilgandan keyin oddiy matn wishlist sifatida saqlanadi
        saved = await h.say(2, "kitob, choy, sharf")
        assert "Wishlist saqlandi" in saved[-1].text
        assert h.db.get_wish(2) == "kitob, choy, sharf"

    asyncio.run(scenario())


def test_language_switch_with_buttons(tmp_path):
    async def scenario():
        h = Harness(tmp_path / "lang.db")
        menu = await h.say(5, "/lang")
        codes = {b.callback_data for row in menu[-1].reply_markup.inline_keyboard for b in row}
        assert codes == {"lang:uz", "lang:ru", "lang:kk", "lang:en", "lang:ky"}

        chosen = await h.click(5, "lang:ru")
        assert "Язык изменён" in chosen[-1].text
        welcome = await h.say(5, "/start")
        assert "Тайный обмен" in welcome[-1].text

    asyncio.run(scenario())


def test_telegram_language_is_used_until_user_picks_one(tmp_path):
    async def scenario():
        h = Harness(tmp_path / "tglang.db")
        out = await h.say(6, "/start", tg_lang="kk-KZ")
        assert "жасырын сыйлық" in out[-1].text

        # noma'lum til: ingliz tili
        out = await h.say(7, "/start", tg_lang="fr")
        assert "A secret gift exchange" in out[-1].text

        # foydalanuvchi tanlagan til Telegram tilidan ustun
        await h.click(6, "lang:en")
        out = await h.say(6, "/privacy", tg_lang="kk-KZ")
        assert "Privacy policy" in out[-1].text

    asyncio.run(scenario())


def test_story_image_is_sent_as_photo(tmp_path):
    async def scenario():
        h = Harness(tmp_path / "story.db")
        await h.say(1, "/new")
        await h.say(1, "Story")
        await h.say(1, "-")
        code = _code_from(await h.say(1, "-"))

        await h.say(1, "/story")
        assert len(h.session.photos) == 1
        photo = h.session.photos[-1].photo
        assert photo.filename == "secret-santa-story.png"

        # tugma orqali ham ishlaydi
        await h.click(1, f"story:{code}")
        assert len(h.session.photos) == 2

        # o'yinda bo'lmagan odam rasm ololmaydi
        stranger = await h.click(42, f"story:{code}")
        assert "Bu o'yin sizniki emas." in stranger[-1].text
        assert len(h.session.photos) == 2

    asyncio.run(scenario())
