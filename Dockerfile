FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FLASK_APP=run.py
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
# CPU-only PyTorch keeps the image smaller; remove the extra index if you want the default wheels.
RUN pip install --no-cache-dir torch --extra-index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt \
 && python -m spacy download en_core_web_sm
COPY . .
RUN useradd -m appuser && mkdir -p uploads instance && chown -R appuser /app
USER appuser
EXPOSE 5000
# Models (Sentence-BERT) are downloaded on first use into the container's cache; mount a volume to persist them.
CMD ["gunicorn", "-b", "0.0.0.0:5000", "-w", "2", "--timeout", "120", "run:app"]
