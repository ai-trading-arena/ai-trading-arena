#!/usr/bin/env bash
# Download Crystal Ball's history (kalshi-data release) into data/kalshi/. Used by workflows.
set -euo pipefail
mkdir -p data/kalshi
gh release download kalshi-data -R "$GITHUB_REPOSITORY" -D data/kalshi --clobber || echo "no kalshi-data release yet: Crystal Ball backtest skipped"
