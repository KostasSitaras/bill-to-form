FROM node:24-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package*.json ./
COPY THIRD_PARTY_NOTICES.txt /THIRD_PARTY_NOTICES.txt
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ENABLE_LIVE_API=false
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ backend/
COPY evaluation/ evaluation/
COPY frontend/public/demo/ frontend/public/demo/
COPY THIRD_PARTY_NOTICES.txt COPYRIGHT.txt ./
COPY --from=frontend /build/dist frontend/dist/
RUN useradd --create-home app && mkdir -p /app/data && chown -R app:app /app
USER app
EXPOSE 8000
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
