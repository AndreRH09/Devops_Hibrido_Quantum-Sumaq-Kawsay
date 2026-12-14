FROM python:3.13-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DATA_DIR=/data

COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt

COPY . .
RUN useradd --uid 10001 app && mkdir /data && chown app /data
USER app
VOLUME /data

# Al final: cambiar de commit no invalida la capa de dependencias
ARG GIT_SHA=dev
ENV GIT_SHA=$GIT_SHA

EXPOSE 8000
# Un solo proceso: la cola local vive en memoria de este proceso
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
