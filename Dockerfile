FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 \
    DIGICELL_PRACTICE=0 PORT=8080
WORKDIR /app
COPY requirements.txt requirements-vector.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && mkdir -p /var/lib/aydin && chown 10001:10001 /var/lib/aydin
COPY digicell/ digicell/
COPY kit/kb/jsonl/ kit/kb/jsonl/
COPY data/knowledge.npz data/knowledge.sha256 data/
ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
USER 10001:10001
RUN python -m digicell.vector_store verify
EXPOSE 8080
CMD ["python", "-m", "digicell.event"]
