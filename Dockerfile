FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    IPDB_PATH=/data/ipinfo_lite.db

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ipdb.py tg.py ./

RUN useradd -r -u 10001 botuser && mkdir -p /data && chown -R botuser:botuser /app /data
USER botuser

CMD ["python", "tg.py"]
