#!/bin/sh
# Paweł's company1 simulation on 127.0.0.1:8001 (where backend/fakeiot_adapter.py reads it), then the app.
set -e
python Simulations/company1/run.py > /tmp/fakeiot-company1.log 2>&1 &
exec python -m uvicorn deploy.server:app --host 0.0.0.0 --port "${PORT:-8080}" --proxy-headers --forwarded-allow-ips='*'
