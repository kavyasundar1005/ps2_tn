FROM mcr.microsoft.com/playwright/python:v1.49.0-noble

RUN useradd --create-home --shell /bin/bash inspector
WORKDIR /app
COPY worker.py /app/worker.py
RUN pip install --no-cache-dir fastapi uvicorn

USER inspector
EXPOSE 9000
CMD ["uvicorn", "worker:app", "--host", "0.0.0.0", "--port", "9000"]
