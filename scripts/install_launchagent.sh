#!/usr/bin/env bash
set -euo pipefail

LABEL="com.samguan.screenshotqa"
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-$(command -v python)}"

PLIST_DIR="${HOME}/Library/LaunchAgents"
PLIST_PATH="${PLIST_DIR}/${LABEL}.plist"
LOG_DIR="${HOME}/Library/Logs"

mkdir -p "${PLIST_DIR}" "${LOG_DIR}"

cat >"${PLIST_PATH}" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
  <dict>
    <key>Label</key>
    <string>${LABEL}</string>
    <key>ProgramArguments</key>
    <array>
      <string>${PYTHON_BIN}</string>
      <string>${PROJECT_DIR}/main.py</string>
    </array>
    <key>WorkingDirectory</key>
    <string>${PROJECT_DIR}</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>${LOG_DIR}/screenshot_qa.launchagent.out.log</string>
    <key>StandardErrorPath</key>
    <string>${LOG_DIR}/screenshot_qa.launchagent.err.log</string>
  </dict>
</plist>
PLIST

echo "Wrote: ${PLIST_PATH}"

DOMAIN="gui/${UID}"
launchctl bootout "${DOMAIN}" "${PLIST_PATH}" >/dev/null 2>&1 || true
launchctl bootstrap "${DOMAIN}" "${PLIST_PATH}"
launchctl kickstart -k "${DOMAIN}/${LABEL}"

echo "Installed + started LaunchAgent: ${LABEL}"
echo "Logs:"
echo "  ${LOG_DIR}/screenshot_qa.launchagent.out.log"
echo "  ${LOG_DIR}/screenshot_qa.launchagent.err.log"
echo
echo "Note: you may need to grant Accessibility/Input Monitoring/Screen Recording to:"
echo "  ${PYTHON_BIN}"
