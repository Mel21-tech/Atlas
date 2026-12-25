FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt
COPY engine.py fast.py market.py news.py push.py dossier.py analyst.py backtest.py server.py /app/
COPY static /app/static
RUN useradd --system --uid 10001 --create-home atlas && mkdir -p /data && chown -R atlas:atlas /data /app
USER atlas
ENV PYTHONUNBUFFERED=1 ATLAS_HOST=0.0.0.0 ATLAS_DATA=/data PORT=8080
EXPOSE 8080
CMD ["python","server.py"]
