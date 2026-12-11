#!/bin/sh
# Apply pending migrations, start a virtual display for the headed browser,
# then hand PID 1 to the server process.
set -eu
alembic upgrade head
# PCSO blocks headless browsers, so the lotto check runs Chromium headed. With no
# display in the container, give it Xvfb. The app stays PID 1 (unlike under
# xvfb-run), so it receives SIGTERM directly; Xvfb ends with the container.
if [ "${RCAD_BROWSER_HEADLESS:-false}" != "true" ] && [ -z "${DISPLAY:-}" ]; then
    Xvfb :99 -screen 0 1280x800x24 -nolisten tcp >/dev/null 2>&1 &
    export DISPLAY=:99
fi
exec "$@"
