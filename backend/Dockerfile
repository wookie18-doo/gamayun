FROM ghcr.io/astral-sh/uv:0.11.7-python3.14-trixie AS uv

# -----------------------------------
# STAGE 1: prod stage
# Only install main dependencies
# -----------------------------------
FROM python:3.14-slim-trixie AS prod
RUN apt-get update && apt-get install -y \
  gcc \
  fonts-dejavu-core \
  && rm -rf /var/lib/apt/lists/*

ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy
ENV UV_PROJECT_ENVIRONMENT=/usr/local
ENV UV_PYTHON_DOWNLOADS=never
ENV UV_NO_MANAGED_PYTHON=1

WORKDIR /app/src

# Copied (not bind-mounted) deliberately: `--mount=type=bind,source=<host
# file>` fails with "Permission denied" under rootless Podman + SELinux
# (Fedora) even though the same files are readable via COPY -- a
# known Buildah/userns quirk that doesn't show up under Docker. COPY here
# gives the identical layer-caching behavior (deps only reinstall when
# these two files change) and works the same under both Podman and Docker.
COPY pyproject.toml uv.lock ./

RUN --mount=from=uv,source=/usr/local/bin/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project --no-dev

COPY . .

RUN --mount=from=uv,source=/usr/local/bin/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# -----------------------------------
# STAGE 3: development build
# Includes dev dependencies
# -----------------------------------
FROM prod AS dev

RUN --mount=from=uv,source=/usr/local/bin/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --all-groups
