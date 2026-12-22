FROM python:3.12-slim
LABEL org.opencontainers.image.title="InfraccionesBA Torre de Control" \
      org.opencontainers.image.version="0.2.0"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 INFRACCIONES_DB=/data/operacion.sqlite PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m pip install --no-cache-dir '.[drive]'
RUN useradd --create-home --uid 10001 app && mkdir /data && chown app:app /data
USER app
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=3).read()" || exit 1
CMD ["uvicorn", "infraccionesba.web:app", "--host", "0.0.0.0", "--port", "8080"]
