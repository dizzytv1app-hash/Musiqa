FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
# yt-dlp YouTube uchun JS runtime talab qiladi
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno
WORKDIR /app
COPY requirements.txt requirements-shazam.txt ./
# shazamio versiyasi boshqa kutubxonalar bilan to'qnashsa, bot Shazam'siz ishga tushadi
RUN pip install --no-cache-dir -r requirements.txt -r requirements-shazam.txt \
    || (echo "OGOHLANTIRISH: shazamio o'rnatilmadi, Shazam ishlamaydi" \
        && pip install --no-cache-dir -r requirements.txt)
COPY . .
CMD ["python", "main.py"]
