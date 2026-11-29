#!/usr/bin/env bash
# Copy the host SDK into every tenant app (prototype stand-in for an npm package). Run from the repo root.
set -e
for app in tenants/*/app; do
  mkdir -p "$app/src"
  cp platform/sdk/rn/voice.js "$app/src/voice.js"
  echo "synced -> $app/src/voice.js"
done
