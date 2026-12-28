#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
docker build --tag coresome-local-test:browser-phase242-resolute - < Browser.Dockerfile
