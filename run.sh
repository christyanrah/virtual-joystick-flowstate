#!/usr/bin/env bash
# Sobe o joystick virtual de 6 eixos. Deixe este terminal aberto
# enquanto joga; Ctrl+C remove o dispositivo.
set -euo pipefail
cd "$(dirname "$0")"
exec python3 virtual_joystick.py "$@"
