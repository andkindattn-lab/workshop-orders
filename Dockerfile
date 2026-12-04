FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1

COPY *.py ./
COPY data ./data

VOLUME ["/app/data"]

CMD ["python", "main.py"]
