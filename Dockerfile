FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install --yes --no-install-recommends passwd \
    && rm -rf /var/lib/apt/lists/* \
    && addgroup --system app \
    && adduser --system --ingroup app app

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --upgrade pip \
    && pip install -r /app/requirements.txt

COPY casino_virtual /app/casino_virtual
COPY scripts /app/scripts
COPY tests /app/tests
RUN mkdir -p /app/casino_virtual/staticfiles \
    && chown -R app:app /app

USER app
EXPOSE 8000
CMD ["sh", "-c", "python casino_virtual/manage.py migrate --noinput && python casino_virtual/manage.py collectstatic --noinput && gunicorn config.wsgi:application --chdir casino_virtual --bind 0.0.0.0:8000 --workers 3 --access-logfile - --error-logfile -"]

