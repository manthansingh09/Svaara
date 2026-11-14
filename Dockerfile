# ---- Svaara: voice screening API + patient app + doctor portal ----
ARG BASE_IMAGE=python:3.12-slim
FROM ${BASE_IMAGE} AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# libsndfile ships inside the soundfile wheel and FFmpeg inside the av wheel,
# so no system audio packages are needed.
WORKDIR /app
COPY requirements.txt .
RUN (python3 -m pip --version >/dev/null 2>&1 || python3 -m ensurepip) \
 && python3 -m pip install -r requirements.txt

COPY svaara ./svaara
COPY migrations ./migrations
COPY alembic.ini gunicorn.conf.py docker-entrypoint.sh ./
RUN sed -i 's/\r$//' docker-entrypoint.sh && chmod 755 docker-entrypoint.sh
RUN useradd --system --uid 10001 --home /app svaara \
 && mkdir -p /tmp && chmod 1777 /tmp \
 && mkdir -p /app/data && chown -R svaara /app/data /app/svaara/static
USER svaara

ENV SVAARA_ENV=production \
    SVAARA_AUTO_CREATE_TABLES=false \
    PORT=8000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python3 -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/healthz',timeout=4)"

ENTRYPOINT ["/bin/sh", "./docker-entrypoint.sh"]
CMD ["python3", "-m", "gunicorn", "svaara.main:app", "-c", "gunicorn.conf.py"]
