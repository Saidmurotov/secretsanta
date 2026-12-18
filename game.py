"""Qur'a mantig'i. Telegram va baza bilan bog'liq kod yo'q, shuning uchun alohida testlanadi."""

from __future__ import annotations

import random
from collections.abc import Sequence

MIN_PARTICIPANTS = 3
# Bepul o'yinda ishtirokchilar soni (tashkilotchi bilan birga). Undan ortig'i uchun Pro kerak.
FREE_PARTICIPANT_LIMIT = 15


class DrawError(ValueError):
    """Qur'a tashlab bo'lmaydigan holat, masalan ishtirokchi kam."""


def make_pairs(user_ids: Sequence[int], rng: random.Random | None = None) -> dict[int, int]:
    """Har kim bittadan beradi va bittadan oladi. Hech kim o'ziga tushmaydi, ikki kishi bir-birini tanlamaydi.

    Ishtirokchilar bitta halqaga joylanadi: A -> B -> C -> ... -> A.
    Bu usul qayta urinishni talab qilmaydi va har doim to'g'ri natija beradi.
    """
    ids = list(user_ids)
    if len(set(ids)) != len(ids):
        raise DrawError("Ishtirokchilar ro'yxatida takrorlangan odam bor")
    if len(ids) < MIN_PARTICIPANTS:
        raise DrawError(f"Kamida {MIN_PARTICIPANTS} ishtirokchi kerak, hozir {len(ids)} ta")

    rng = rng or random.Random()
    order = ids[:]
    rng.shuffle(order)
    n = len(order)
    return {order[i]: order[(i + 1) % n] for i in range(n)}
