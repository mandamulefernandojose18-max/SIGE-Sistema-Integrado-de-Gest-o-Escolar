# Dockerfile para o Backend Django REST Framework (SIGEIMA)
FROM python:3.12-slim

# Evita arquivos .pyc e forca flush imediato de stdout/stderr
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV DJANGO_SETTINGS_MODULE=config.settings.production

WORKDIR /app

# Dependencias de sistema para compilar pacotes e manipular imagens/documentos
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libjpeg-dev \
    zlib1g-dev \
    libfreetype6-dev \
    fonts-liberation \
    fonts-dejavu-core \
    libreoffice-writer \
    libreoffice-math \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Instalacao de dependencias Python
COPY requirements.txt /app/
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir --no-deps rapidocr-onnxruntime==1.4.4

# Copia codigo-fonte do Backend
COPY . /app/

# Remove venv local e caches locais caso tenham sido copiados
RUN rm -rf /app/venv /app/.pytest_cache /app/__pycache__

EXPOSE 8000

# O `seed` NÃO corre aqui: reescrevia os planos do SaaS (preços e limites editados no Gestor de planos) a cada arranque e
# repunha a senha dos Super Admin. Numa instalação nova correr uma vez: docker compose exec backend python manage.py seed
CMD ["sh", "-c", "python manage.py migrate --noinput && gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --threads 4 --worker-class gthread --worker-tmp-dir /dev/shm --timeout 900 --keep-alive 65"]
