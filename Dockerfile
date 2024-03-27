FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CREAMLINE_DB=/data/creamline.db

WORKDIR /app

COPY requirements.lock pyproject.toml README.md ./
COPY src ./src

RUN pip install --no-cache-dir -r requirements.lock \
    && pip install --no-cache-dir -e . --no-deps \
    && useradd --create-home creamline \
    && mkdir -p /data \
    && chown creamline:creamline /data

USER creamline
VOLUME ["/data"]

HEALTHCHECK --interval=60s --timeout=10s --retries=3 \
    CMD creamline system health || exit 1

ENTRYPOINT ["creamline"]
CMD ["--help"]
