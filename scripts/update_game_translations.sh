#!/bin/bash
set -e

echo "Updating game translations..."

docker exec -it mindwaves_web python manage.py makemessages \
  -l en -l uk -l es -l fr -l de -l it -l pt -l nl -l pl \
  --ignore=venv/* --ignore=static/admin/* --ignore=static/debug_toolbar/*

docker exec -it mindwaves_web python manage.py compilemessages

echo "Translations updated successfully!"
