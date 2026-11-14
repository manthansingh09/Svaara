#!/bin/sh
set -e
# apply database migrations, then start the app
python3 -m alembic upgrade head
exec "$@"
