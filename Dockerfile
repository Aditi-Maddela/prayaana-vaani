# Prayaana Vaani - Python standard library only, so there is no pip install step.
FROM python:3.12-slim

# Defaults match app/server.py. DB_PATH points at /data, which docker-compose
# mounts as a named volume so tickets survive container restarts.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=3000 \
    HOST=0.0.0.0 \
    DB_PATH=/data/prayana_vaani.db \
    CANCEL_WINDOW_SECONDS=30

WORKDIR /srv

# Run as a normal user, not root. /data is created here and owned by that user,
# so a new named volume mounted on it is writable.
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /data \
    && chown appuser:appuser /data

COPY --chown=appuser:appuser app ./app

USER appuser
EXPOSE 3000

# Healthy when GET /api/health answers. Uses Python itself (slim image has no curl).
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT', '3000'), timeout=3)" || exit 1

CMD ["python", "-m", "app.server"]
