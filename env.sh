cd "$(dirname "$0")"
umask 077
export PATH="$PWD/.venv/bin:$PWD/.tools:/opt/homebrew/bin:$PATH"
if [[ -f .tools/wheels/dmg-overrides.txt ]]; then
    # uv splits its override list on spaces, including those in Application Support.
    export UV_OVERRIDE=.tools/wheels/dmg-overrides.txt
fi
LISTEN_MODELS="$PWD/.models"
if [[ -s .state/model-path ]]; then
    LISTEN_MODELS="$(cat .state/model-path)"
fi
export LISTEN_MODELS
export STANDARD_ASR_MODEL_DIR="$LISTEN_MODELS/standard" HF_HOME="$LISTEN_MODELS/hf" HF_HUB_DISABLE_XET=1
export HF_HUB_DOWNLOAD_TIMEOUT=120 HF_HUB_ETAG_TIMEOUT=30
