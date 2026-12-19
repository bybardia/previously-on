#!/bin/sh
exec 2>/dev/null
cd "$DROID_PLUGIN_ROOT" || exit 0

# Prefer the Windows launcher over Microsoft Store aliases.
case "$OS" in
  Windows_NT) py -3 -I -S -B hooks/session_start.py && exit 0 ;;
esac
python3 -I -S -B hooks/session_start.py ||
python -I -S -B hooks/session_start.py ||
py -I -S -B hooks/session_start.py ||
exit 0
