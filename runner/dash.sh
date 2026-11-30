#!/bin/bash
# Live campaign dashboard (rich TUI). The old one-shot text version is dash-plain.sh.
exec python3 "$(dirname "$0")/dash.py" "$@"
