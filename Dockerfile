# Immagine unica per Jarvis e per il gateway email: cambia solo il comando di avvio.
#   Jarvis:        python -m uvicorn main_api:app --host 0.0.0.0 --port 8000   (default)
#   Gateway email: python -m gateway_email.app serve                          (override in Kubernetes)
#
# Build: docker build -t jarvis:locale .
# Il contenuto di workspace/ viene copiato come seme: nel cluster un initContainer lo copia
# nel volume persistente, senza sovrascrivere i file già presenti. Nessun segreto nell'immagine:
# le chiavi arrivano dall'ambiente, e config/extensions.json legge gli URL da variabili.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

RUN useradd --uid 10001 --create-home jarvis \
    && mkdir -p /app/data /app/logs \
    && chown -R jarvis:jarvis /app/data /app/logs

USER 10001
EXPOSE 8000 8080

CMD ["python", "-m", "uvicorn", "main_api:app", "--host", "0.0.0.0", "--port", "8000"]
