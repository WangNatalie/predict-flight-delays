# API image for hosts such as Render, Railway or Fly.io. The web app (frontend/) deploys to Vercel.
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY pyproject.toml ./
COPY backend ./backend
RUN pip install --no-cache-dir -e .
COPY configs ./configs
COPY models/final ./models/final
COPY data/processed/scored_flights.parquet data/processed/hourly_counts.parquet ./data/processed/
COPY data/raw/airports.csv ./data/raw/
CMD ["sh", "-c", "uvicorn delay_ahead.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
