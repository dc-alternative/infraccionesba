FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
CMD ["python", "-m", "infraccionesba", "demo", "--work-dir", "/app/var/demo"]
