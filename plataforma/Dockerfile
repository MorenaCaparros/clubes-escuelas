FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN PLAT_SECRET_KEY=solo-para-compilar python manage.py collectstatic --noinput
RUN useradd -m app && mkdir -p privado && chown -R app privado
USER app
EXPOSE 8000
CMD ["sh", "-c", "python diagnostico_base.py; python manage.py migrate --noinput && gunicorn config.wsgi --bind 0.0.0.0:${PORT:-8000} --workers 2 --threads 3 --timeout 60"]
