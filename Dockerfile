FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 \
    AYDIN_PRACTICE=0 AYDIN_STATE_DIR=/var/lib/aydin PORT=8080
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && mkdir -p /var/lib/aydin && chown 10001:10001 /var/lib/aydin
COPY ayla/ ayla/
COPY kit/kb/jsonl/ kit/kb/jsonl/
USER 10001:10001
EXPOSE 8080
CMD ["python", "-m", "ayla.event"]
