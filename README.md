# Secret Santa bot

Telegram'da yashirin sovg'a almashish boti. Python 3.11+, aiogram 3, SQLite, Pillow + qrcode (story rasmi).

Tillar: o'zbek, rus, qozoq, ingliz, qirg'iz. Til tartibi: foydalanuvchi `/lang` bilan tanlagan til, bo'lmasa Telegram tili, noma'lum bo'lsa ingliz tili.

## Lokal ishga tushirish

1. Telegram'da @BotFather'ga `/newbot` yozing va tokenni oling.
2. Muhitni tayyorlang:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. Testlar: `python -m pytest -q`
4. Botni ishga tushiring: `BOT_TOKEN=<token> python bot.py`
5. Telegram'da botga `/new` yozing.

## Oqim

1. Tashkilotchi `/new` yozadi, nom, byudjet va sanani kiritadi, bot havola beradi.
2. Ishtirokchilar havolani bosadi, bot ochiladi va ular o'yinga qo'shiladi. `/wish matn` bilan wishlist yozadilar.
3. Tashkilotchi `/status` bilan kim qo'shilganini ko'radi va `/draw` bilan qur'ani tashlaydi (kamida 3 kishi).
4. Har kim shaxsiy xabarda o'z sovg'a oluvchisini oladi. Keyin ham `/my` bilan ko'rishi mumkin.

## Buyruqlar

| Buyruq | Kim uchun | Vazifa |
|---|---|---|
| `/new` | hamma | yangi o'yin yaratish |
| `/wish matn` | ishtirokchi | wishlistni yozish yoki ko'rish |
| `/my` | ishtirokchi | qur'a natijasi (sovg'a oluvchi) |
| `/status [kod]` | tashkilotchi | ishtirokchilar va holat |
| `/draw [kod]` | tashkilotchi | qur'a tashlash |
| `/pro [kod]` | tashkilotchi | o'yinni Pro qilish (Telegram Stars, bitta o'yin uchun) |
| `/privacy` | hamma | maxfiylik siyosati |
| `/story [kod]` | tashkilotchi | Instagram story uchun 1080×1920 rasm (QR kod bilan). Ishtirokchilar uchun ham tugma bor |
| `/lang` | hamma | tilni tanlash |
| `/cancel` | hamma | joriy amalni bekor qilish |

## Serverga joylash (VPS, Ubuntu 22.04+)

```bash
sudo useradd -r -m -d /opt/secret-santa santa
sudo mkdir -p /opt/secret-santa/data
sudo cp -r . /opt/secret-santa/
cd /opt/secret-santa && sudo -u santa python3 -m venv .venv
sudo -u santa .venv/bin/pip install -r requirements.txt
```

`.env` faylini yarating (tokenni kodga yozmang):

```bash
echo "BOT_TOKEN=<sizning_token>" | sudo tee /opt/secret-santa/.env
sudo chmod 600 /opt/secret-santa/.env
sudo chown -R santa:santa /opt/secret-santa
```

`/etc/systemd/system/secret-santa.service`:

```ini
[Unit]
Description=Secret Santa Telegram bot
After=network-online.target
Wants=network-online.target

[Service]
User=santa
WorkingDirectory=/opt/secret-santa
EnvironmentFile=/opt/secret-santa/.env
Environment=DB_PATH=/opt/secret-santa/data/santa.db
ExecStart=/opt/secret-santa/.venv/bin/python bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Ishga tushirish va loglar:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now secret-santa
journalctl -u secret-santa -f
```

## Muhim eslatmalar

- Bot polling rejimida ishlaydi, domen yoki HTTPS shart emas.
- `/new` bosqichlari xotirada saqlanadi. Bot qayta ishga tushsa, yarim tugatilgan yangi o'yin bekor bo'ladi. MVP uchun qabul qilinadi.
- Saqlanadigan ma'lumot: Telegram ID, ism, username, wishlist, o'yin nomi, byudjet va sana. Telefon raqami va manzil so'ralmaydi.
- Tashkilotchi ishtirokchilar ro'yxatini ko'radi, lekin juftliklarni ko'rmaydi.
- `data/santa.db` faylini muntazam zaxiralang: `cp /opt/secret-santa/data/santa.db ~/backup-$(date +%F).db`
- Bepul o'yinda 15 kishi (tashkilotchi bilan birga). Ko'proq uchun tashkilotchi `/pro` orqali bitta o'yinni Pro qiladi. To'lov Telegram Stars (XTR) bilan, narx `PRO_PRICE_STARS` (bot.py, taklif: 50). To'lovlar `payments` jadvalida saqlanadi, qaytarish kerak bo'lsa `telegram_payment_charge_id` bilan `refundStarPayment` ishlatiladi.
- Maxfiylik aloqasi: `messages.py` dagi `SUPPORT_CONTACT` ga o'z username'ingizni yozing (masalan `"@sizning_username"`). Bo'sh qolsa, `/privacy` shu jumlani beradi: «bot egasi bilan bog'laning».
- Eski `santa.db` fayli avtomatik yangilanadi (`pro` ustuni qo'shiladi). Yangi o'yinlar uchun faylni o'chirib, qayta yaratish ham mumkin.
- Story rasmi: Bot Instagram'ga to'g'ridan-to'g'ri joylay olmaydi. Rasm yuklab olinadi va foydalanuvchi o'zi Instagram story'ga qo'yadi. Shriftlar `fonts/` papkasida (DejaVu Sans, Bold).
- Tarjimalar `i18n.py` da. Qozoq va qirg'iz tarjimalarini ona tilida tekshirish tavsiya etiladi. Testlar barcha tillarda kalitlar va `{o'zgaruvchi}` lar mosligini tekshiradi.
- Ma'lum cheklovlar: ishtirokchi o'yindan chiqa olmaydi (`/leave` yo'q), o'yinni o'chirish yo'q, shaxsiy ma'lumotlar bo'yicha mahalliy talablar hali tekshirilmagan.

## Dushanba testi uchun checklist

- [ ] 3 ta yaqin guruh (5–8 kishi) bilan test
- [ ] `/new` → nom, byudjet, sana → havola ishlaydi
- [ ] Qo'shilish, takroriy havola, `/wish`
- [ ] `/status` ishtirokchilar sonini to'g'ri ko'rsatadi
- [ ] `/draw`: hech kim o'ziga tushmaydi, hamma shaxsiy xabar oladi
- [ ] `/my` qur'adan keyin ishlaydi
- [ ] Qur'adan keyin qo'shilish rad etiladi
- [ ] «Do'stlarga yuborish» tugmasi havolani ulashish oynasini ochadi
- [ ] Qur'a xabarlaridagi «O'zingiz ham o'yin yarating» tugmasi botda yangi o'yin oqimini boshlaydi
- [ ] `/privacy` matni chiqadi, `SUPPORT_CONTACT` to'ldirilgan
- [ ] `/lang` orqali 5 ta tilning har birini tanlash, Telegram tili bo'yicha avtomatik tanlash
- [ ] «📸 Story uchun rasm» tugmasi rasm yuboradi, QR kod skanerlanadi va havola ochiladi
- [ ] Qo'shilgandan keyin wishlist so'rovi chiqadi (yoki «⏭ Keyinroq»)
- [ ] Bepul limit: 16-chi kishi rad etiladi, `/pro` to'lovi o'tgach qo'shiladi (haqiqiy to'lov, o'zingiz bajaring)
