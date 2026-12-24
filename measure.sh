#!/bin/bash
set -e
source "$(dirname "$0")/env.sh"
python bench.py ane short meeting
python bench.py mlx short meeting
python bench.py ane meeting:diarized_json
