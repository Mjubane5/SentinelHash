FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SENTINEL_HOST=0.0.0.0 \
    SENTINEL_PORT=5000 \
    SENTINEL_TARGETS=/watched \
    SENTINEL_INTERVAL=2

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY monitor.py sentinel.py app.py ./
COPY templates/ templates/

# Run as an unprivileged user; the watched folder is mounted read-only.
RUN useradd --system --uid 10001 --no-create-home sentinel \
 && mkdir -p /watched /baselines \
 && chown sentinel /baselines
USER sentinel

EXPOSE 5000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"SENTINEL_PORT\",\"5000\")}/api/status', timeout=4)"

# Default: the web dashboard. For the CLI, override the command, e.g.
#   docker run --rm -v /etc/nginx:/watched:ro sentinelhash python sentinel.py /watched --once
CMD ["python", "app.py"]
