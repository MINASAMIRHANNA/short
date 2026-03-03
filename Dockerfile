FROM python:3.12-slim

WORKDIR /app

RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates tzdata sqlite3 libgomp1 \
  && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
COPY requirements.ai_gatekeeper.txt /app/requirements.ai_gatekeeper.txt
RUN python -m pip install --no-cache-dir -U pip setuptools wheel \
  && python -m pip install --no-cache-dir -r /app/requirements.txt \
  && (python -m pip install --no-cache-dir --only-binary=:all: -r /app/requirements.ai_gatekeeper.txt \
      || python -m pip install --no-cache-dir -r /app/requirements.ai_gatekeeper.txt)

COPY pump_hunter_futures_ws.py /app/pump_hunter_futures_ws.py
COPY ai_gatekeeper.py /app/ai_gatekeeper.py
COPY nautilus_executor_worker.py /app/nautilus_executor_worker.py
COPY binance_rest.py /app/binance_rest.py
COPY config.py /app/config.py
COPY quality.py /app/quality.py
COPY redis_queue.py /app/redis_queue.py
COPY signal_event.py /app/signal_event.py
COPY ai_store.py /app/ai_store.py
COPY ai_store_diag.py /app/ai_store_diag.py
COPY ai_model.py /app/ai_model.py
COPY oi_provider.py /app/oi_provider.py
COPY oms /app/oms
COPY tools /app/tools

RUN mkdir -p /app/state /app/models/current /app/cache

ENV PYTHONUNBUFFERED=1

CMD ["python", "pump_hunter_futures_ws.py"]
