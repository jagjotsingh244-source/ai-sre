#!/bin/sh
# Puts the last commit online: sh aisre/foundation/deploy.sh
#   --max 1               never more than one copy
#   --concurrency 500     each page that watches a case holds one connection, for minutes
#   --no-cpu-throttling   keeps working after it answered, or a case would stop halfway
#   --set-secrets         the server reads the keys itself. They're never in this file or in the package
set -eu
package=$(mktemp -d)
trap 'rm -rf "$package"' EXIT
sh "$(dirname "$0")/pack.sh" "$package"
secrets=PASSCODE=PASSCODE:latest,DATABASE_URL=DATABASE_URL:latest
# Langfuse is only a copy. Without its keys the server runs just the same
for name in LANGFUSE_SECRET_KEY LANGFUSE_PROJECT_ID; do
  if gcloud secrets describe "$name" --project pinecart-ai-sre >/dev/null 2>&1; then secrets="$secrets,$name=$name:latest"; fi
done
gcloud run deploy ai-sre --source "$package" \
  --project pinecart-ai-sre --region asia-south1 \
  --max 1 --concurrency 500 --no-cpu-throttling --allow-unauthenticated \
  --service-account ai-sre-server@pinecart-ai-sre.iam.gserviceaccount.com \
  --set-secrets "$secrets"
