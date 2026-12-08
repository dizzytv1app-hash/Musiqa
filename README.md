# Universal Media Downloader Bot

Python 3.11 · Aiogram 3 · SQLite · yt-dlp · ffmpeg

## Muhit o'zgaruvchilari
| Nomi | Majburiy | Izoh |
|---|---|---|
| BOT_TOKEN | ha | @BotFather dan (har bot uchun alohida token!) |
| SUPER_ADMIN_IDS | ha | Telegram ID, vergul bilan: `123,456` |
| `DB_PATH` | yo'q | Render'da `/data/bot.db` (persistent disk) |
| `COOKIES_FILE` | yo'q | YouTube/Instagram kirish talab qilsa, cookies.txt yo'li |
| `COOKIES_B64` | yo'q | Render'da cookies.txt ning base64 ko'rinishi (maxfiy) |
| `MAX_FILE_MB` | yo'q | standart 50 |
| RATE_LIMIT_SECONDS | yo'q | standart 1.0 |
| MAX_CONCURRENT_DOWNLOADS | yo'q | standart 3 |

## Lokal ishga tushirish
```
pip install -r requirements.txt -r requirements-shazam.txt
cp .env.example .env   # BOT_TOKEN va SUPER_ADMIN_IDS ni yozing
python main.py
```
`ffmpeg` o'rnatilgan bo'lishi kerak.

## Render'ga qo'yish
1. Loyiha fayllari GitHub repo **ildizida** bo'lsin (Dockerfile eng yuqorida).
2. Render → New → **Blueprint** (render.yaml'ni o'qiydi) yoki New → **Background Worker** (Docker).
3. Environment: `BOT_TOKEN`, `SUPER_ADMIN_IDS`, `DB_PATH=/data/bot.db`.
4. Disk: mount path `/data`, 1 GB (aks holda baza har deployda o'chadi).
5. YouTube botdan himoyalanishi chiqsa, Chrome'dan YouTube `cookies.txt` eksport qiling va `base64 -w 0 cookies.txt` natijasini Render → Environment → `COOKIES_B64` ga Secret sifatida kiriting. `COOKIES_FILE=/data/cookies.txt` bo'lib qolsin.
6. Deploy → Logs'da "Start polling" chiqishini kuting.

### TelegramConflictError
Bir xil bot tokeni bilan faqat bitta polling instance ishlashi mumkin. Render'da eski service'ni o'chiring yoki to'xtating, lokal kompyuterdagi `python main.py` jarayonini ham to'xtating va Render'da **Background Worker** ishlayotganini tekshiring. Web Service tanlansa, Render "No open ports detected" ko'rsatadi; bot uchun Blueprint/Worker tanlanadi.

## Admin
`/admin` — statistika, foydalanuvchilar, xabar yuborish, manbalar, musiqa tizimi, majburiy obuna, adminlar, sozlamalar.
Majburiy obuna uchun bot kanalda **admin** bo'lishi kerak.

## Cheklovlar
- Faqat ochiq kontent. Instagram/TikTok/Facebook/Pinterest uchun rasmiy yuklash API yo'q, `yt-dlp` ishlatiladi; sayt o'zgarsa vaqtincha buzilishi mumkin.
- Server IP'dan YouTube to'sishi mumkin → `cookies.txt` kerak bo'ladi.
- Telegram bot fayl limiti 50 MB (yuborish), 20 MB (foydalanuvchidan qabul qilish).
- Shazam: norasmiy `shazamio`; o'zgarsa `services/music_identification.py` ni rasmiy xizmatga almashtiring.
- Reverb va boshqa audio effektlar `ffmpeg` bilan taxminiy yasaladi.
- Bot qayta ishga tushsa, eski xabarlardagi tugmalar eskiradi.
