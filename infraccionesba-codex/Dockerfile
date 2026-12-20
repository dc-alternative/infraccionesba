FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 INFRACCIONES_DB=/data/operacion.sqlite
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
RUN useradd --create-home --uid 10001 app && mkdir /data && chown app:app /data
USER app
EXPOSE 8080
CMD ["uvicorn", "infraccionesba.web:app", "--host", "0.0.0.0", "--port", "8080"]
