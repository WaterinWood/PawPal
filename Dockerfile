# PawPal production image
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    APP_TIMEZONE=Asia/Singapore
# fonts: Latin (DejaVu) + Chinese (Noto CJK) for the Instagram / LOST-poster share images
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .

# SQLite database, secret key and uploads live in volumes so they survive redeploys
RUN useradd --create-home pawpal && mkdir -p instance app/static/uploads/pets app/static/uploads/posts \
    && chown -R pawpal:pawpal /app
USER pawpal
VOLUME ["/app/instance", "/app/app/static/uploads"]

EXPOSE 8000
CMD ["gunicorn", "-c", "gunicorn.conf.py", "wsgi:app"]
