# syntax=docker/dockerfile:1

FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build

COPY pyproject.toml README.md ./
COPY app ./app
COPY scripts ./scripts

RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install .

# Download minimal runtime 100k CJK fonts, compile Unihan+IDS+Xinhua DB, and build 100k glyph vector index
RUN /opt/venv/bin/python scripts/fetch_assets.py --runtime-only \
    && /opt/venv/bin/python scripts/build_dict_db.py \
    && /opt/venv/bin/python scripts/build_glyph_index.py \
    && rm -rf data/raw


FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PORT=8080

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 libglib2.0-0 libgl1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY app ./app
COPY web ./web
COPY --from=builder /build/data/omnihan.db ./data/omnihan.db
COPY --from=builder /build/data/glyph_index.npz ./data/glyph_index.npz
COPY --from=builder /build/data/fonts ./data/fonts

EXPOSE 8080

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
