
FROM python:3.11-slim-bookworm

WORKDIR /app

ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

RUN pip install --no-cache-dir fastapi uvicorn playwright==1.49.0 \
    && playwright install chromium --with-deps \
    && rm -rf /var/lib/apt/lists/* /root/.cache

RUN useradd --create-home inspector

COPY worker.py /app/worker.py

USER inspector

EXPOSE 9000

CMD ["uvicorn", "worker:app", "--host", "0.0.0.0", "--port", "9000"]
