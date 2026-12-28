#!/bin/sh
# Puts what goes up to the live server into an empty folder: sh aisre/foundation/pack.sh <folder>
# It's a list of what may go up, and only committed files count. So a .env or a private note can't slip in.
set -eu
git archive -o "$1/package.tar" HEAD -- Dockerfile pyproject.toml uv.lock aisre shop.bundle \
  environment/incidents environment/runbooks environment/team.json
tar -xf "$1/package.tar" -C "$1"
rm "$1/package.tar"
