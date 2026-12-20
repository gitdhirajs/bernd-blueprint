#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
: "${DISCORD_WEBHOOK_URL:?Set the private webhook in the environment}"
export AZALYST_STATE_SUFFIX=_funding_swing
export AZALYST_DATA_DIR="$PWD"
export FP_SWING_REFRESH=1
case "$1" in
  scan) exec ../venv/bin/python -u run_scanner.py --profile funding_swing --no-open --strategy weekly ;;
  touch) exec ../venv/bin/python -u bernd_touch.py --live ;;
  *) exit 2 ;;
esac
