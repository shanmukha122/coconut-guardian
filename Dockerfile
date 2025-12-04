# --- Stage 1: Build Frontend ---
FROM node:18-alpine AS frontend-build
WORKDIR /app
ARG GEMINI_API_KEY=""
ENV GEMINI_API_KEY=$GEMINI_API_KEY
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

# --- Stage 2: Backend Runtime ---
FROM python:3.11-slim
WORKDIR /app

# Install minimal system dependencies (if required by some Python wheels)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
  && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Copy backend source and built frontend
COPY backend /app/backend
COPY --from=frontend-build /app/dist /app/dist

# Environment
ENV PYTHONUNBUFFERED=1

# Use gunicorn and bind to Render-provided $PORT
CMD ["sh", "-c", "gunicorn backend.app:app --bind 0.0.0.0:$PORT --preload"]