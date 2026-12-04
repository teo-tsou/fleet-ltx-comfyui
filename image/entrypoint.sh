#!/bin/sh
# Starts ComfyUI with everything it writes on the app's volume (/data) and nothing fetched from the internet.
#   /data/output   generated videos and images (what you download)
#   /data/input    uploaded images (image-to-video first frames)
#   /data/user     ComfyUI's settings, saved workflows and its database
#   /data/models   models fetched by the fallback (the registry's are mounted read-only under /intedge/models)
set -eu

DATA="${LTX_DATA_DIR:-/data}"
for d in output input temp user/default/workflows models; do
  mkdir -p "$DATA/$d"
done

# The official LTX-2.5 workflows, refreshed at every start under their own folder (the version this image ships);
# a workflow a user saves under another name is never touched.
OFFICIAL="$DATA/user/default/workflows/LTX-2.5 official"
mkdir -p "$OFFICIAL"
cp -f /opt/ltx/workflows/*.json "$OFFICIAL/"

# shellcheck disable=SC2086  # LTX_EXTRA_ARGS is a list of flags from the chart's values
exec python /opt/ComfyUI/main.py \
  --listen 0.0.0.0 \
  --port "${LTX_PORT:-8188}" \
  --disable-auto-launch \
  --offline \
  --extra-model-paths-config /opt/ltx/extra_model_paths.yaml \
  --output-directory "$DATA/output" \
  --input-directory "$DATA/input" \
  --temp-directory "$DATA/temp" \
  --user-directory "$DATA/user" \
  --database-url "sqlite:///$DATA/user/comfyui.db" \
  --max-upload-size "${LTX_MAX_UPLOAD_MB:-50}" \
  --log-stdout \
  ${LTX_EXTRA_ARGS:-}
