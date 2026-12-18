import random
import sqlite3

import pytest

from db import Database
from game import DrawError, make_pairs


@pytest.fixture
def db(tmp_path):
    return Database(str(tmp_path / "test.db"))


def add_users(db, users):
    for uid, name in users:
        db.upsert_user(uid, name, None)


def test_full_game_flow(db):
    add_users(db, [(1, "Ali"), (2, "Vali"), (3, "Gul"), (4, "Dil")])
    game = db.create_game(1, "Test o'yin", "100 000 so'm", "31-dekabr")

    assert db.add_participant(game["id"], 1) is True
    assert db.add_participant(game["id"], 1) is False  # takroriy qo'shilish
    for uid in (2, 3, 4):
        db.add_participant(game["id"], uid)
    assert len(db.participants(game["id"])) == 4

    db.set_wish(2, "kitob")
    assert db.get_wish(2) == "kitob"
    assert db.get_game_by_code(game["code"])["drawn"] == 0

    names = {p["user_id"]: p["first_name"] for p in db.participants(game["id"])}
    pairs = make_pairs(list(names), random.Random(7))
    db.save_draw(game["id"], pairs)

    assert db.open_games_of(1) == []  # qur'adan keyin ochiq emas
    with pytest.raises(DrawError):
        db.save_draw(game["id"], pairs)  # ikkinchi marta tashlab bo'lmaydi

    for giver, receiver in pairs.items():
        rows = db.assignments_for(giver)
        assert len(rows) == 1
        assert rows[0]["title"] == "Test o'yin"
        assert rows[0]["receiver_name"] == names[receiver]


def test_open_games_list_only_undrawn(db):
    add_users(db, [(1, "Ali"), (2, "Vali"), (3, "Gul")])
    first = db.create_game(1, "Birinchi", None, None)
    db.create_game(1, "Ikkinchi", None, None)
    assert len(db.open_games_of(1)) == 2

    for uid in (1, 2, 3):
        db.add_participant(first["id"], uid)
    db.save_draw(first["id"], make_pairs([1, 2, 3], random.Random(0)))
    assert [g["title"] for g in db.open_games_of(1)] == ["Ikkinchi"]


def test_user_name_update_and_wish_default(db):
    db.upsert_user(5, "Eski", "old")
    db.upsert_user(5, "Yangi", "new")
    assert db.get_wish(5) is None
    game = db.create_game(5, "X", None, None)
    assert db.participants(game["id"]) == []


def test_game_codes_are_unique(db):
    add_users(db, [(1, "Ali")])
    codes = {db.create_game(1, f"O'yin {i}", None, None)["code"] for i in range(50)}
    assert len(codes) == 50


def test_pro_payment_is_recorded_once(db):
    add_users(db, [(1, "Ali")])
    game = db.create_game(1, "X", None, None)
    assert db.get_game(game["id"])["pro"] == 0
    assert db.record_pro_payment(game["id"], 1, "charge-1", 50) is True
    assert db.record_pro_payment(game["id"], 1, "charge-1", 50) is False
    assert db.get_game(game["id"])["pro"] == 1


def test_count_and_is_participant(db):
    add_users(db, [(1, "Ali"), (2, "Vali")])
    game = db.create_game(1, "X", None, None)
    db.add_participant(game["id"], 1)
    assert db.count_participants(game["id"]) == 1
    assert db.is_participant(game["id"], 1) is True
    assert db.is_participant(game["id"], 2) is False


def test_old_database_gets_pro_column(tmp_path):
    """Eski santa.db (pro ustunisiz) ochilganda ustun avtomatik qo'shiladi."""
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE users (user_id INTEGER PRIMARY KEY, first_name TEXT NOT NULL, username TEXT, wish TEXT);
        CREATE TABLE games (
            id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE, organizer_id INTEGER NOT NULL,
            title TEXT NOT NULL, budget TEXT, exchange_date TEXT, drawn INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    conn.execute("INSERT INTO games (code, organizer_id, title) VALUES ('abc', 1, 'Eski')")
    conn.commit()
    conn.close()

    db = Database(str(path))
    assert db.get_game_by_code("abc")["pro"] == 0
