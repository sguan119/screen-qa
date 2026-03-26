#!/usr/bin/env bash
set -euo pipefail

LABEL="com.samguan.screenshotqa"
PLIST_PATH="${HOME}/Library/LaunchAgents/${LABEL}.plist"
DOMAIN="gui/${UID}"

if [[ -f "${PLIST_PATH}" ]]; then
  launchctl bootout "${DOMAIN}" "${PLIST_PATH}" >/dev/null 2>&1 || true
  rm -f "${PLIST_PATH}"
  echo "Uninstalled LaunchAgent: ${LABEL}"
else
  echo "Not installed: ${PLIST_PATH}"
fi
