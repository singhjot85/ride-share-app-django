# syntax=docker/dockerfile:1
ARG PYTHON_VERSION=3.12

# ==================================================
# Stage 0: Fetch the official python docker image
# ==================================================
FROM python:${PYTHON_VERSION}-slim AS python-image

# =====================================================
# Step 1 (Build Stage): Dependencies installation layer
# =====================================================
FROM python-image AS python-build-stage

RUN apt-get update \
    && apt-get install --no-install-recommends -y \
    build-essential \
    libpq-dev \
    pipx \
    git \
    && rm -rf /var/lib/apt/lists/*

RUN pipx install poetry==2.4.1 && \
    pipx inject poetry poetry-plugin-export

# Use pipx environment to get the actual path
# ENV PATH="$(pipx environment --value PIPX_BIN_DIR):${PATH}"
ENV PATH="/root/.local/bin:${PATH}"

COPY backend/pyproject.toml backend/poetry.lock /
COPY backend/core-common-django-apps /core-common-django-apps

# Remove --extras "dev" in the production image.
RUN --mount=type=cache,target=/root/.cache/pypoetry \
    poetry export \
    -f requirements.txt \
    --output requirements.txt \
    --without-hashes \
    --extras "dev"

RUN --mount=type=cache,target=/root/.cache/pip \
    pip wheel \
    --wheel-dir /usr/src/app/wheels \
    -r requirements.txt


    # ===============================================================================
# Step 2 (Run Stage): Whatever is installed, ship in final image along with code
# ================================================================================
FROM python-image AS python-run-stage

RUN apt-get update \
    && apt-get install --no-install-recommends -y \
    curl \
    libpq5 \
    gdal-bin \
    # Commented out to reduce runtime image size (headers/static libs are build-time only).
    # Re-enable if a runtime package requires GDAL development headers.
    # libgdal-dev \
    libgeos-c1t64 \
    tesseract-ocr \
    tesseract-ocr-eng \
    tesseract-ocr-hin \
    && rm -rf /var/lib/apt/lists/*

# Copy installed wheels
COPY --from=python-build-stage /usr/src/app/wheels /wheels

# Install dependencies from wheels
RUN pip install --no-cache-dir \
    --no-index \
    --find-links=/wheels \
    /wheels/* \
    && rm -rf /wheels

# Set a work-directory and copy backend code
WORKDIR /backend

COPY backend/ .

# Collect static files once at image build time instead of on every container start.
RUN PYTHONPATH=/backend:/backend/core-common-django-apps \
    DJANGO_SETTINGS_MODULE=config.settings.local \
    DJANGO_STATIC_ROOT=/backend/staticfiles \
    python manage.py collectstatic --noinput

COPY compose/local/backend/django/start.sh /scripts/django-start.sh
COPY compose/local/backend/celery-worker/start.sh /scripts/worker-start.sh
COPY compose/local/backend/celery-beat/start.sh /scripts/beat-start.sh


RUN sed -i 's/\r$//' /scripts/*.sh \
    && chmod +x /scripts/*.sh


CMD ["/scripts/django-start.sh"]
