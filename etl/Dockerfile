FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y cron gettext-base dos2unix && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY etl.py /app/etl.py
COPY crontab.template /etc/cron.d/etl-cron.template
COPY entrypoint.sh /app/entrypoint.sh

RUN dos2unix /etc/cron.d/etl-cron.template /app/entrypoint.sh && chmod +x /app/entrypoint.sh

CMD ["/app/entrypoint.sh"]