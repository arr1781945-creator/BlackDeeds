FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y \
    gcc \
    libpq-dev \
    libssl-dev \
    libffi-dev \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

RUN mkdir -p /app/logs /app/staticfiles /app/media

RUN addgroup --system blackdeeds && adduser --system --ingroup blackdeeds blackdeeds
RUN chown -R blackdeeds:blackdeeds /app
USER blackdeeds

EXPOSE 8000
