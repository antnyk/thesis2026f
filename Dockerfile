# The backend API image. Build from the project root:  docker build -t metro-api .
FROM python:3.13-slim

# Which model goes into the image: docker build --build-arg MODEL=xgb_metro_... .
# Also allow the same model in .dockerignore
ARG MODEL=xgb_metro_20261111_054547

# No .pyc files, and logs go straight to Cloud Run's log view
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# XGBoost uses OpenMP, which the slim image doesn't have
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Requirements first: this layer is reused as long as requirements.txt doesn't change,
# so changing the code doesn't reinstall the packages
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# The shared code, the same files training and evaluation use
COPY src/processing/features.py src/processing/busyness.py src/processing/holiday_data.py \
     src/processing/baseball_data.py processing/
# The model and its meta file
COPY models/${MODEL}.ubj models/${MODEL}_meta.json model/
# The API code and its data tables
COPY backend/app app/

# predictor.py reads PROCESSING_DIR and MODEL_PATH. Cloud Run sets PORT itself, 8080 by default
ENV PROCESSING_DIR=/app/processing \
    MODEL_PATH=/app/model/${MODEL}.ubj \
    PORT=8080

# Not as root
RUN useradd --create-home api
USER api

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
