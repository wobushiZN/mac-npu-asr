#!/bin/bash
set -euo pipefail
resources="$(cd "$(dirname "$0")" && pwd)"
runtime="$HOME/Library/Application Support/听录"
"$resources/Launcher" --stage-runtime
"$runtime/run" setup
touch "$runtime/.setup-complete"
open "$resources/../.."
