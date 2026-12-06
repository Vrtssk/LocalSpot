#!/bin/sh
set -eu

python manage.py check
exec "$@"