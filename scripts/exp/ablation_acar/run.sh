#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "$0")/common.sh"
check_search_data
bash "$here/build.sh"
bash "$here/search.sh"
