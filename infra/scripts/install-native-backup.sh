#!/bin/bash
set -euo pipefail
umask 077
root="$(cd "$(dirname "$0")/../.." && pwd)"
label=local.shtab.backup
domain="gui/$(id -u)"
folder="$HOME/Library/LaunchAgents"
file="$folder/$label.plist"
test -f "$root/data/native/.env"
mkdir -p "$folder"
"$root/.venv/bin/python" - "$file" "$root" "$label" <<'PY'
import plistlib
import sys
from pathlib import Path

file, root, label = sys.argv[1:]
log = f"{root}/data/native/backup.log"
job = {
    "Label": label,
    "WorkingDirectory": root,
    "ProgramArguments": ["/bin/bash", f"{root}/infra/scripts/backup.sh", "native"],
    "StartCalendarInterval": {"Hour": 3, "Minute": 15},
    "StandardOutPath": log,
    "StandardErrorPath": log,
}
Path(file).write_bytes(plistlib.dumps(job))
PY
plutil -lint "$file"
if launchctl print "$domain/$label" >/dev/null 2>&1; then
  launchctl bootout "$domain/$label"
fi
launchctl bootstrap "$domain" "$file"
launchctl kickstart "$domain/$label"
