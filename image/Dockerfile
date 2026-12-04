# ComfyUI v0.47.0 + ComfyUI-LTXVideo v1.1.1 for LTX-2.5, CUDA 13.0 (PyTorch cu130 wheels; the GPU driver comes from
# the node). Build from the repository root:  docker build -f image/Dockerfile -t <registry>/ltx-comfyui:<tag> .
#
# Pinned: both base images by digest, ComfyUI and the LTX nodes by commit (checked after the fetch), every Python
# package by version and sha256 (pip --require-hashes --no-deps, binary wheels only). No model, no download and no
# package manager at run time: the image holds code only.

# ---- sources, fetched by commit and checked -------------------------------------------------------------------------
FROM alpine/git:v2.54.0@sha256:6a1fdb962814ca11508ca8d1bab94375b5b7ac4e4a9a40981c29fc32c02f095d AS sources

ARG COMFYUI_REPO=https://github.com/Comfy-Org/ComfyUI.git
ARG COMFYUI_COMMIT=4ff9e8438fef74e5953a852e9ce22b738f0c837a
ARG LTX_NODES_REPO=https://github.com/Lightricks/ComfyUI-LTXVideo.git
ARG LTX_NODES_COMMIT=ced6bad92b82f90028e1e1fd5a37527302550fc5

SHELL ["/bin/sh", "-euc"]
RUN fetch() { \
      dir="$1"; repo="$2"; commit="$3"; \
      git init -q "$dir"; \
      git -C "$dir" remote add origin "$repo"; \
      git -C "$dir" fetch -q --depth 1 origin "$commit"; \
      git -C "$dir" -c advice.detachedHead=false checkout -q FETCH_HEAD; \
      test "$(git -C "$dir" rev-parse HEAD)" = "$commit"; \
      rm -rf "$dir/.git"; \
    }; \
    fetch /src/ComfyUI "$COMFYUI_REPO" "$COMFYUI_COMMIT"; \
    fetch /src/ComfyUI-LTXVideo "$LTX_NODES_REPO" "$LTX_NODES_COMMIT"; \
    # no ComfyUI-Manager: nothing installs nodes or models at run time
    rm -rf /src/ComfyUI/custom_nodes/* ; \
    mv /src/ComfyUI-LTXVideo /src/ComfyUI/custom_nodes/ComfyUI-LTXVideo

# ---- runtime --------------------------------------------------------------------------------------------------------
FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

LABEL org.opencontainers.image.title="ltx-comfyui" \
      org.opencontainers.image.description="ComfyUI v0.47.0 with ComfyUI-LTXVideo v1.1.1 for Lightricks LTX-2.5" \
      org.opencontainers.image.licenses="GPL-3.0-only AND LicenseRef-LTX-2-Community-License"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # nothing reaches Hugging Face or any hub at run time (models come from the platform or the fetch init container)
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    HF_HUB_DISABLE_TELEMETRY=1 \
    DO_NOT_TRACK=1 \
    HOME=/tmp

COPY image/requirements.lock.txt /opt/ltx/requirements.lock.txt
RUN python -m pip install --require-hashes --no-deps --only-binary :all: -r /opt/ltx/requirements.lock.txt \
 && python -m pip check

COPY --from=sources /src/ComfyUI /opt/ComfyUI
COPY workflows/ /opt/ltx/workflows/
COPY image/extra_model_paths.yaml /opt/ltx/extra_model_paths.yaml
COPY image/entrypoint.sh /opt/ltx/entrypoint.sh
COPY image/fetch_models.py /opt/ltx/fetch_models.py
COPY models/manifest.json /opt/ltx/manifest.json

# compile once at build time (the root filesystem is read-only at run time), then a non-root user owns nothing here
RUN python -m compileall -q /opt/ComfyUI /opt/ltx \
 && chmod 0555 /opt/ltx/entrypoint.sh \
 && useradd --uid 10001 --gid 0 --no-create-home --home-dir /tmp --shell /usr/sbin/nologin comfy

USER 10001:0
WORKDIR /opt/ComfyUI
EXPOSE 8188
ENTRYPOINT ["/opt/ltx/entrypoint.sh"]
