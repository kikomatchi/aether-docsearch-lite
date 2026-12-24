FROM python:3.12.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd --gid 10001 docsearch \
    && useradd --uid 10001 --gid 10001 --no-create-home docsearch \
    && mkdir /app/data \
    && chown docsearch:docsearch /app/data

FROM base AS runtime-dependencies
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt

FROM runtime-dependencies AS test
COPY requirements-dev.txt .
RUN python -m pip install --no-cache-dir -r requirements-dev.txt
COPY app ./app
COPY tests ./tests
USER docsearch
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

FROM runtime-dependencies AS runtime
COPY app ./app
ENV DATABASE_PATH=/app/data/docsearch.db
USER docsearch
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=2).close()"]
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
