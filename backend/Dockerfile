# syntax=docker/dockerfile:1
FROM ubuntu:24.04 AS base
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv tesseract-ocr ca-certificates && rm -rf /var/lib/apt/lists/*

FROM base AS build
WORKDIR /srv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON=/usr/bin/python3 UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
# The optional "ca" secret is only for networks that inspect TLS.
RUN --mount=type=secret,id=ca --mount=type=cache,target=/root/.cache/uv \
    if [ -s /run/secrets/ca ]; then export SSL_CERT_FILE=/run/secrets/ca PIP_CERT=/run/secrets/ca; fi; \
    python3 -m venv /opt/uv && /opt/uv/bin/pip install -q uv==0.11.32 && /opt/uv/bin/uv sync --frozen --no-dev --no-install-project
COPY dealerdefense ./dealerdefense
COPY migrations ./migrations
COPY alembic.ini ./

FROM base
RUN useradd --system --uid 10001 --home /srv app && install -d -o app /srv/var /srv/var/storage
COPY --from=build /srv /srv
WORKDIR /srv
ENV PATH=/srv/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/srv
USER app
EXPOSE 8000
# One process per container keeps metrics correct. Run more containers to scale.
CMD ["uvicorn", "dealerdefense.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header", "--no-access-log"]
