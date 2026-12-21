#!/usr/bin/env bash
# Preserve the encryption key already stored in an existing n8n data volume.
set -Eeuo pipefail
cd "$(dirname "$0")"
[[ -f .env ]] || { echo "Run ./setup.sh first"; exit 1; }
set -a
# shellcheck disable=SC1091
source .env
set +a

# Build only the n8n image so `compose run` can mount the exact Compose volume
# even on a first installation. This command does not start/recreate n8n.
docker compose build n8n >/dev/null

stored_key="$(docker compose run --rm --no-deps --user 0:0 --entrypoint node n8n -e '
const fs = require("fs");
const p = "/home/node/.n8n/config";
try {
  const c = JSON.parse(fs.readFileSync(p, "utf8"));
  if (typeof c.encryptionKey === "string" && c.encryptionKey.length > 0) process.stdout.write(c.encryptionKey);
} catch (e) {
  if (e.code !== "ENOENT") { console.error(e.message); process.exit(2); }
}
' 2>/dev/null || true)"

if [[ -n "$stored_key" && "$stored_key" != "$N8N_ENCRYPTION_KEY" ]]; then
  python3 - "$stored_key" <<'PY'
import pathlib, sys
p = pathlib.Path('.env')
key = sys.argv[1]
lines = p.read_text().splitlines()
found = False
out = []
for line in lines:
    if line.startswith('N8N_ENCRYPTION_KEY='):
        if not found:
            out.append('N8N_ENCRYPTION_KEY=' + key)
            found = True
    else:
        out.append(line)
if not found:
    out.append('N8N_ENCRYPTION_KEY=' + key)
p.write_text('\n'.join(out) + '\n')
p.chmod(0o600)
PY
  echo "Reused the encryption key from the existing n8n data volume and synchronized .env."
elif [[ -n "$stored_key" ]]; then
  echo "n8n encryption key already matches the existing data volume."
else
  echo "No existing n8n encryption key found; keeping the newly generated .env key for first initialization."
fi
