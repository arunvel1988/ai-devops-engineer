#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [[ -f .env ]]; then
  echo ".env already exists. Leaving it untouched."
  echo "For an existing installation run: ./upgrade-env.sh"
  exit 0
fi

cp .env.example .env
random_secret() { openssl rand -hex 32; }
set_env() {
  local key="$1" value="$2"
  if grep -qE "^${key}=" .env; then
    sed -i "s|^${key}=.*|${key}=${value}|" .env
  else
    printf '\n%s=%s\n' "$key" "$value" >> .env
  fi
}

set_env POSTGRES_PASSWORD "$(random_secret)"
set_env APPROVAL_API_KEY "$(random_secret)"
set_env DASHBOARD_ACCESS_KEY "$(random_secret)"
set_env N8N_WEBHOOK_KEY "$(random_secret)"
set_env N8N_ENCRYPTION_KEY "$(random_secret)"
set_env AUTO_CLOSE_VERIFIED "true"
set_env PLANE_DONE_STATE "Done"

echo
echo "Fresh installation setup"
echo "------------------------"
echo "A Groq API key is needed for AI investigation."
read -r -s -p "Paste your Groq API key (input hidden): " GROQ_KEY
echo
if [[ -n "$GROQ_KEY" ]]; then
  set_env GROQ_API_KEY "$GROQ_KEY"
fi
unset GROQ_KEY

echo
echo "Created .env and generated local secrets."
echo "Plane API settings are intentionally left as placeholders until Plane is installed."
echo "After Plane setup, edit these values in .env:"
echo "  PLANE_API_URL"
echo "  PLANE_API_KEY"
echo "  PLANE_WORKSPACE_SLUG"
echo "  PLANE_PROJECT_ID"
echo "  PLANE_ASSIGNEE_EMAIL"
echo
echo "Next: ./plane/bootstrap.sh"
echo "Keep .env private. Do not paste tokens or passwords into chat."
