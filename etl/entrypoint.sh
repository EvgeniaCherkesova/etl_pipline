#!/bin/sh
set -e

envsubst < /etc/cron.d/etl-cron.template > /etc/cron.d/etl-cron
chmod 0644 /etc/cron.d/etl-cron
touch /var/log/cron.log

cron
tail -F /var/log/cron.log