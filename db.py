"""SQLite qatlami. Barcha so'rovlar shu faylda."""

from __future__ import annotations

import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from game import DrawError

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id    INTEGER PRIMARY KEY,
    first_name TEXT NOT NULL,
    username   TEXT,
    wish       TEXT,
    lang       TEXT,
    tg_lang    TEXT
);
CREATE TABLE IF NOT EXISTS games (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    code          TEXT NOT NULL UNIQUE,
    organizer_id  INTEGER NOT NULL REFERENCES users(user_id),
    title         TEXT NOT NULL,
    budget        TEXT,
    exchange_date TEXT,
    drawn         INTEGER NOT NULL DEFAULT 0,
    pro           INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS participants (
    game_id   INTEGER NOT NULL REFERENCES games(id),
    user_id   INTEGER NOT NULL REFERENCES users(user_id),
    target_id INTEGER REFERENCES users(user_id),
    PRIMARY KEY (game_id, user_id)
);
CREATE TABLE IF NOT EXISTS payments (
    charge_id TEXT PRIMARY KEY,
    user_id   INTEGER NOT NULL,
    game_id   INTEGER NOT NULL REFERENCES games(id),
    stars     INTEGER NOT NULL,
    paid_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        with self._conn() as conn:
            conn.executescript(SCHEMA)
            self._migrate(conn)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        """Eski santa.db fayllarga yangi ustunlarni qo'shadi. CREATE TABLE ustunni o'zi qo'shmaydi."""
        games = {row["name"] for row in conn.execute("PRAGMA table_info(games)")}
        if "pro" not in games:
            conn.execute("ALTER TABLE games ADD COLUMN pro INTEGER NOT NULL DEFAULT 0")
        users = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
        for column in ("lang", "tg_lang"):
            if column not in users:
                conn.execute(f"ALTER TABLE users ADD COLUMN {column} TEXT")

    # --- foydalanuvchilar -------------------------------------------------

    def upsert_user(
        self,
        user_id: int,
        first_name: str | None,
        username: str | None,
        tg_lang: str | None = None,
    ) -> None:
        with self._conn() as c:
            c.execute(
                """
                INSERT INTO users (user_id, first_name, username, tg_lang) VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    first_name = excluded.first_name,
                    username   = excluded.username,
                    tg_lang    = COALESCE(excluded.tg_lang, users.tg_lang)
                """,
                (user_id, first_name or "Ishtirokchi", username, tg_lang),
            )

    def set_lang(self, user_id: int, lang: str) -> None:
        with self._conn() as c:
            c.execute("UPDATE users SET lang = ? WHERE user_id = ?", (lang, user_id))

    def user_langs(self, user_id: int) -> tuple[str | None, str | None]:
        """(foydalanuvchi tanlagan til, Telegram tili). Ikkalasi ham bo'lmasa None."""
        with self._conn() as c:
            row = c.execute("SELECT lang, tg_lang FROM users WHERE user_id = ?", (user_id,)).fetchone()
            return (row["lang"], row["tg_lang"]) if row else (None, None)

    def set_wish(self, user_id: int, wish: str) -> None:
        with self._conn() as c:
            c.execute("UPDATE users SET wish = ? WHERE user_id = ?", (wish, user_id))

    def get_wish(self, user_id: int) -> str | None:
        with self._conn() as c:
            row = c.execute("SELECT wish FROM users WHERE user_id = ?", (user_id,)).fetchone()
            return row["wish"] if row else None

    # --- o'yinlar ---------------------------------------------------------

    def create_game(
        self, organizer_id: int, title: str, budget: str | None, exchange_date: str | None
    ) -> dict:
        with self._conn() as c:
            code = secrets.token_hex(4)
            while c.execute("SELECT 1 FROM games WHERE code = ?", (code,)).fetchone():
                code = secrets.token_hex(4)
            cur = c.execute(
                "INSERT INTO games (code, organizer_id, title, budget, exchange_date) VALUES (?, ?, ?, ?, ?)",
                (code, organizer_id, title, budget, exchange_date),
            )
            return {"id": cur.lastrowid, "code": code}

    def get_game(self, game_id: int) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
            return dict(row) if row else None

    def get_game_by_code(self, code: str) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM games WHERE code = ?", (code,)).fetchone()
            return dict(row) if row else None

    def open_games_of(self, organizer_id: int) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM games WHERE organizer_id = ? AND drawn = 0 ORDER BY id",
                (organizer_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def record_pro_payment(self, game_id: int, user_id: int, charge_id: str, stars: int) -> bool:
        """To'lovni yozadi va o'yinni Pro qiladi. Bir xil charge_id ikki marta qayd etilmaydi.

        True qaytaradi, agar to'lov shu paytda birinchi marta qayd etilgan bo'lsa.
        """
        with self._conn() as c:
            cur = c.execute(
                "INSERT OR IGNORE INTO payments (charge_id, user_id, game_id, stars) VALUES (?, ?, ?, ?)",
                (charge_id, user_id, game_id, stars),
            )
            if cur.rowcount == 0:
                return False
            c.execute("UPDATE games SET pro = 1 WHERE id = ?", (game_id,))
            return True

    # --- ishtirokchilar ---------------------------------------------------

    def add_participant(self, game_id: int, user_id: int) -> bool:
        """True qaytaradi, agar foydalanuvchi shu paytda birinchi marta qo'shilgan bo'lsa."""
        with self._conn() as c:
            cur = c.execute(
                "INSERT OR IGNORE INTO participants (game_id, user_id) VALUES (?, ?)",
                (game_id, user_id),
            )
            return cur.rowcount == 1

    def is_participant(self, game_id: int, user_id: int) -> bool:
        with self._conn() as c:
            row = c.execute(
                "SELECT 1 FROM participants WHERE game_id = ? AND user_id = ?",
                (game_id, user_id),
            ).fetchone()
            return row is not None

    def count_participants(self, game_id: int) -> int:
        with self._conn() as c:
            row = c.execute("SELECT COUNT(*) AS n FROM participants WHERE game_id = ?", (game_id,)).fetchone()
            return row["n"]

    def participants(self, game_id: int) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                """
                SELECT u.user_id, u.first_name, u.wish, p.target_id
                FROM participants p
                JOIN users u ON u.user_id = p.user_id
                WHERE p.game_id = ?
                ORDER BY u.first_name, u.user_id
                """,
                (game_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def save_draw(self, game_id: int, pairs: dict[int, int]) -> None:
        with self._conn() as c:
            row = c.execute("SELECT drawn FROM games WHERE id = ?", (game_id,)).fetchone()
            if row is None:
                raise DrawError("O'yin topilmadi")
            if row["drawn"]:
                raise DrawError("Qur'a allaqachon tashlangan")
            for giver, receiver in pairs.items():
                c.execute(
                    "UPDATE participants SET target_id = ? WHERE game_id = ? AND user_id = ?",
                    (receiver, game_id, giver),
                )
            c.execute("UPDATE games SET drawn = 1 WHERE id = ?", (game_id,))

    def assignments_for(self, user_id: int) -> list[dict]:
        """Foydalanuvchining qur'a natijalari (faqat tashlangan o'yinlar)."""
        with self._conn() as c:
            rows = c.execute(
                """
                SELECT g.id AS game_id, g.code, g.title, g.budget, g.exchange_date,
                       r.first_name AS receiver_name, r.wish AS receiver_wish
                FROM participants p
                JOIN games g ON g.id = p.game_id
                JOIN users r ON r.user_id = p.target_id
                WHERE p.user_id = ? AND g.drawn = 1
                ORDER BY g.id
                """,
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]
