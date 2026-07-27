FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY pyproject.toml README.md ./
RUN mkdir -p app && touch app/__init__.py
RUN pip install --no-cache-dir .
COPY app ./app
RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/data /app/storage/uploads /app/storage/exports /app/storage/chroma \
    && chown -R appuser:appuser /app

COPY docker-entrypoint.sh ./docker-entrypoint.sh
RUN chmod 755 /app/docker-entrypoint.sh && chown appuser:appuser /app/docker-entrypoint.sh

USER appuser
EXPOSE 8000
ENTRYPOINT ["/bin/sh", "/app/docker-entrypoint.sh"]
