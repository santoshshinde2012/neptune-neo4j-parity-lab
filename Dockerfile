# The parity lab HTTP API as a small, non-root container (compose profile "api"; make api-up).
# Base images are pinned by multi-architecture digest; Dependabot proposes updates.

FROM ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af AS uv

FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
# Dependencies first (cached layer), then the project itself, both from the lock file only.
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS runtime
LABEL org.opencontainers.image.title="neptune-neo4j-parity-lab-api" \
      org.opencontainers.image.source="https://github.com/santoshshinde2012/neptune-neo4j-parity-lab" \
      org.opencontainers.image.licenses="MIT"
# Pull Debian security fixes released after the base image was built (the local image scan, `make scan-images`, gates on them).
RUN apt-get update \
    && apt-get -y upgrade --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*
RUN groupadd --system --gid 10001 parity \
    && useradd --system --uid 10001 --gid parity --no-create-home --shell /usr/sbin/nologin parity \
    && mkdir -p /app/var/audit \
    && chown -R parity:parity /app/var
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY data ./data
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PARITY_API_HOST=0.0.0.0
USER 10001:10001
EXPOSE 8090
# Liveness only. Readiness (backends and Keycloak reachable) is GET /readyz, used by the compose healthcheck.
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/livez', timeout=2)"]
ENTRYPOINT ["parity"]
CMD ["serve"]
