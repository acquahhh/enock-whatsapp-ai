# Container image for the FastAPI backend (used by Fly.io; also works on
# any host that runs Docker images, such as Koyeb).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies first, so this layer is reused when only code changes.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Copy the code (.dockerignore keeps .env, venv and caches out of the image).
COPY . .

# Run as a normal user, not root.
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

# Download the embedding model during the build, so startup is quick.
RUN python download_model.py

EXPOSE 8080

# Hosts that set $PORT (such as Koyeb) are respected; Fly uses 8080.
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
