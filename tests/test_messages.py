from urllib.parse import quote

from i18n import STRINGS, SUPPORTED, t
from messages import assignment_text, esc, privacy_text, share_url, status_text


def test_html_in_user_input_is_escaped():
    text = assignment_text("uz", "<b>x</b>", None, None, "<i>Ali</i>", "<script>")
    assert "<script>" not in text
    assert "&lt;script&gt;" in text
    assert "<i>Ali</i>" not in text


def test_optional_fields_are_skipped_when_empty():
    text = assignment_text("uz", "Test", None, None, "Vali", None)
    assert "Byudjet" not in text
    assert "Sovg'a sanasi" not in text
    assert "hali yozilmagan" in text


def test_assignment_is_in_selected_language():
    text = assignment_text("ru", "Офис", "100", "31 дек", "Вали", "книга")
    assert "Вы дарите подарок" in text
    assert "Это секрет" in text


def test_status_marks_wishes_and_drawn_state():
    game = {"title": "T", "budget": "50", "exchange_date": None, "code": "abc", "drawn": 0, "pro": 1}
    parts = [
        {"first_name": "Ali", "wish": "kitob"},
        {"first_name": "Vali", "wish": None},
    ]
    text = status_text("uz", game, parts)
    assert "wishlist yozganlar: 1" in text
    assert "✅ Ali" in text and "⏳ Vali" in text
    assert "/draw abc" in text

    game["drawn"] = 1
    assert "Qur'a tashlangan." in status_text("uz", game, parts)


def test_esc_handles_none():
    assert esc(None) == ""


def test_status_shows_free_limit_until_pro():
    game = {"title": "T", "budget": None, "exchange_date": None, "code": "abc", "drawn": 0, "pro": 0}
    assert "Bepul limit: 15 kishi" in status_text("uz", game, [])
    game["pro"] = 1
    assert "Bepul limit" not in status_text("uz", game, [])


def test_share_url_encodes_link_and_title():
    link = "https://t.me/bot?start=j_abc"
    url = share_url(link, "Ofis", "uz")
    assert url.startswith("https://t.me/share/url?url=")
    assert quote(link, safe="") in url
    assert quote("Ofis", safe="") in url


def test_privacy_mentions_stars_and_contact_fallback():
    text = privacy_text("uz")
    assert "Telegram Stars" in text
    assert "bot egasi bilan bog'laning" in text


def test_every_language_has_the_same_keys():
    base = set(STRINGS["en"])
    for code in SUPPORTED:
        assert set(STRINGS[code]) == base, f"{code} kalitlari mos emas"


def test_placeholders_match_across_languages():
    import re

    pattern = re.compile(r"\{(\w+)\}")
    for key, english in STRINGS["en"].items():
        expected = set(pattern.findall(english))
        for code in SUPPORTED:
            assert set(pattern.findall(STRINGS[code][key])) == expected, f"{code}.{key}"


def test_unknown_language_falls_back_to_english():
    assert t("xx", "btn_new") == STRINGS["en"]["btn_new"]
