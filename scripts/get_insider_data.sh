#!/usr/bin/env bash
# Download the whale bot's data (insider-data release) into data/insiders/. Used by workflows.
set -euo pipefail
mkdir -p data/insiders
if ! gh release download insider-data -R "$GITHUB_REPOSITORY" -D data/insiders --clobber; then
  echo "no insider-data release yet: Whale Watcher will hold SPY"
  exit 0
fi
tar xzf data/insiders/prices.tar.gz -C data/insiders
echo "insider data ready: $(ls data/insiders/prices | wc -l) price files"
