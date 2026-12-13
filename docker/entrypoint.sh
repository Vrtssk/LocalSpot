#!/bin/sh
set -eu

python manage.py check
python manage.py migrate --noinput
exec "$@"
