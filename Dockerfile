FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
RUN mkdir -p /app/data/uploads /app/data/threat_feeds

EXPOSE 8010

CMD ["sh", "-c", "mkdir -p /app/data/uploads /app/data/threat_feeds && python -m uvicorn app.main:app --host 0.0.0.0 --port 8010"]
