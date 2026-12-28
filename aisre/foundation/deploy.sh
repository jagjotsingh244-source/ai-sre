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
gcloud run deploy ai-sre --source "$package" \
  --project pinecart-ai-sre --region asia-south1 \
  --max 1 --concurrency 500 --no-cpu-throttling --allow-unauthenticated \
  --service-account ai-sre-server@pinecart-ai-sre.iam.gserviceaccount.com \
  --set-secrets PASSCODE=PASSCODE:latest,DATABASE_URL=DATABASE_URL:latest
