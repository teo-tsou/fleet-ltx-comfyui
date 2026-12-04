# ltx-comfyui-edge

ComfyUI with **Lightricks LTX-2.5** (text-to-video and image-to-video, video with audio), packaged as an
**IntEdge edge app**: a Helm chart with its `fleet.yaml`, a pinned container image, and the two official LTX-2.5
ComfyUI workflows pre-loaded. It is meant for short product-teaser clips, generated on a site's GPU, with nothing
leaving the site.

| | |
|---|---|
| Model | LTX-2.5 distilled, bf16 (`Lightricks/LTX-2.5` @ `69ecadd4932572caf956135d41cbcdbd697aa442`), Gemma 4 12B text encoder, video and audio VAEs, x2 spatial upscaler; prompt enhancer `gemma4_e2b_it_bf16` (`Comfy-Org/gemma-4` @ `63d0f7c476756b88910170c1df75e2384ea1af31`) |
| ComfyUI | v0.47.0, commit `4ff9e8438fef74e5953a852e9ce22b738f0c837a` (LTX-2.5 native since v0.32.0) |
| LTX nodes | ComfyUI-LTXVideo v1.1.1, commit `ced6bad92b82f90028e1e1fd5a37527302550fc5` |
| Runtime | Python 3.12.16 (slim-bookworm, by digest), PyTorch 2.14.1 + CUDA 13.0 wheels, every package hash-locked |
| GPU | one whole GPU with at least 80 GiB (H100 NVL 94 GB, A100/H100 80 GB); NVIDIA driver R580 or newer |
| Runs in | an IntEdge **user cluster** (edge apps deploy to user clusters only) whose GPU pool holds the GPU |

## Repository layout

```
chart/                      the edge app: IntEdge reads chart/fleet.yaml
  fleet.yaml                namespace ltx-comfyui, release ltx-comfyui, reads the platform's intedge-values
  intedge-app.yaml          the two registry model slots: ltx-2-5, gemma-enhancer
  Chart.yaml values.yaml templates/ (Deployment, PVC, Service ClusterIP, NetworkPolicy)
image/
  Dockerfile                base images by digest, ComfyUI + LTX nodes by commit, pip --require-hashes
  requirements.in           what is pinned by hand
  requirements.lock.txt     every package, one version, sha256 of every wheel (tools/lock-requirements.sh)
  extra_model_paths.yaml    where ComfyUI looks for models (registry mounts first, then the volume)
  entrypoint.sh             starts ComfyUI with everything written under /data, --offline
  fetch_models.py           the fallback model fetch (pinned commit, sha256, resume), off by default
models/manifest.json        every model file the workflows load: repository, commit, path, size, sha256
workflows/                  the official LTX-2.5 workflows, unchanged (SHA256SUMS, SOURCE)
tools/                      validate.py, build-image.sh, lock-requirements.sh, pin-hashes.py
```

## Deploy on IntEdge, step by step

### 0. A user cluster with a GPU on the GPU site

Edge apps run in user clusters, never directly on the management cluster. On the site that has the GPUs (on this
estate: **notre-dame-edge**, machine amlal, 2 x NVIDIA H100 NVL 94 GB, as of 2026-12-04), create a user cluster
whose worker pool gets **one whole H100** (Site, GPUs: grant one to the cluster; the cluster's GPU pool: whole GPU),
and turn its GPU stack on. Size the GPU worker for this app: **16 vCPU, 128 GiB memory, 300 GiB disk** (the weights
pass through host memory when they load; the models take about 76 GiB on disk, plus the videos).

The GPU stack's driver must be **R580 or newer** (CUDA 13.0, which this image's PyTorch uses).

### 1. Build the image and pin it

```
tools/build-image.sh <registry>/<path>/ltx-comfyui 0.1.0
```

It runs `tools/validate.py`, builds `image/Dockerfile` from the repository root (about 8 to 10 GiB, mostly PyTorch and
its CUDA libraries), pushes it and prints its digest. Push it to a registry the site pulls from (the IntEdge hub
registry, or a registry the sites mirror through the hub), then write both values in `chart/fleet.yaml`:

```yaml
    image:
      repository: <registry>/<path>/ltx-comfyui
      digest: sha256:<the digest printed>
```

The chart refuses to render without a `sha256:` digest: the app is always deployed by digest, never by tag.

### 2. Publish the repository and sign a version

Create the remote repository, push, and sign a version tag (docs/edge-apps-publish.md):

```
git tag -s v0.1.0 -m "0.1.0: ComfyUI v0.47.0, LTX nodes v1.1.1, LTX-2.5 distilled"
git push origin main v0.1.0
```

A private repository is first connected under **Edge apps, Repositories**.

### 3. Add the edge app (an administrator, in the web interface)

**Edge apps, Add Edge App**:
- **Basics**: name `LTX video (ComfyUI)` (any name), category AI.
- **Source**: the repository address, branch `main`. **Version**: pick `v0.1.0`, signed by your key (trust that key
  for this app when asked). The platform fills in the directory `chart`.
- **Hardware**: "Needs a GPU" is pre-ticked (the fleet.yaml reads the platform's values). Set **at least 80 GiB** of
  GPU memory. CPU 8 cores, memory 48 GiB.
- **Integration**: tick **Exposes a web UI**: port `8188`, namespace `ltx-comfyui`, service `ltx-comfyui`.
- Review, Create.

### 4. Give it the models

The image holds no model. Two ways, the first preferred:

**4a. From the platform's model registry (sovereign: imported once at the hub, verified, signed; no internet at the
site).** Needs the hub's `backend.appInputs.hfImport` and `backend.appInputs.injection` values on (both are **off**
on this hub as of 2026-12-04, and their drills are owed: a platform administrator's decision).

1. Accept the LTX-2.x licence on <https://huggingface.co/Lightricks/LTX-2.5> with the account whose **read-only**
   token you will give (the repository is gated, auto-approved).
2. Model registry, **Import from Hugging Face**, twice:

   | Name | Repository | Revision | Files (`include`) |
   |---|---|---|---|
   | `ltx-2-5` | `Lightricks/LTX-2.5` | `69ecadd4932572caf956135d41cbcdbd697aa442` | `diffusion_models/ltx-2.5-22b-distilled-transformer-bf16.safetensors`, `text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors`, `vae/ltx-2.5-video-vae-bf16.safetensors`, `vae/ltx-2.5-audio-vae-bf16.safetensors`, `latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors` (66.2 GiB) |
   | `gemma-enhancer` | `Comfy-Org/gemma-4` | `63d0f7c476756b88910170c1df75e2384ea1af31` | `text_encoders/gemma4_e2b_it_bf16.safetensors` (9.6 GiB) |

   The hub checks every file against Hugging Face's own SHA-256 at that commit and signs the version.
   **Limit of the web interface today:** its import dialog takes the whole repository; it has no file list. The whole
   `Lightricks/LTX-2.5` repository is about 187 GiB (every variant), which every deploy would then load into the user
   cluster. Use the API's `include` list instead (`POST /api/v1/artifacts/import/hf/plan` then
   `POST /api/v1/artifacts/import/hf` with `repo`, `revision`, `token`, `include`, `name`, the plan's `commit` and its
   licence words in `confirm_licence`), or add a file picker to the dialog first.
3. At deploy (step 5), in **Models and data**, attach `ltx-2-5` to the slot `ltx-2-5` and `gemma-enhancer` to the slot
   `gemma-enhancer`, received **in the IntEdge folder** (the default). They appear read-only at
   `/intedge/models/ltx-2-5` and `/intedge/models/gemma-enhancer`, which `image/extra_model_paths.yaml` reads.

**4b. The fallback: a one-time fetch into the app's volume.** For when 4a is not available. The init container
`fetch-models` downloads only the files of `models/manifest.json` that the registry does not provide, from
`https://huggingface.co/<repo>/resolve/<commit>/<path>` (the commit, never a branch), with resume, a size cap and
SHA-256 checked before the file gets its name; ComfyUI does not start until every file is verified, and the files are
re-hashed at every start. While it is on, the pod may reach public HTTPS addresses (the NetworkPolicy); off, it has no
egress at all.

1. Set `models.download.enabled: true` in `chart/fleet.yaml`, commit, sign and push a new version (`v0.1.1`).
2. Run `python3 -I tools/pin-hashes.py` once (token typed at the prompt) to write the gated files' SHA-256 into
   `models/manifest.json`, commit, and rebuild the image (step 1). Until then the fetch reads Hugging Face's record of
   each file at the pinned commit, which needs the token at every start.
3. After the first deploy, create the token Secret in the user cluster (its kubeconfig from the cluster's page):
   `kubectl -n ltx-comfyui create secret generic hf-token --from-file=token=<file holding a READ-ONLY token>`
   (a file, so the token is not in your shell history or the process list), then delete the waiting pod once so it
   starts with it. The first fetch moves about 76 GiB.

`SECURITY-DEFER:` the fallback's token is a plain Kubernetes Secret in the user cluster, created by hand; the platform's
import (4a) is the path that keeps it encrypted and short-lived.

### 5. Deploy

Edge apps, the app, **Deploy**: the user cluster on notre-dame-edge, the size **Whole GPU, 94 GB**, the models (4a).
The pod starts in a few minutes (the image pull is the long part the first time).

### 6. Open ComfyUI

Edge apps, the app, **Open** (the web UI): the platform proxies it through its own sign-in; ComfyUI is never exposed
by the chart (Service ClusterIP). The proxy carries HTTP, not WebSocket: ComfyUI then polls the queue, so progress
updates arrive less often (Comfy-Org/ComfyUI_frontend `ComfyApi._pollQueue`). To reach it from the site network instead,
an administrator can publish the service (Publish a service, HTTPS, site network); that path does not carry WebSocket
either.

**Workflow, Open, "LTX-2.5 official"**:
- `LTX-2.5_T2V_I2V_Two_Stage_Distilled.json`: start here. Base pass at 960 x 544, x2 upscale and a 3-step refine.
- `LTX-2.5_T2V_I2V_Single_Stage_Distilled.json`: one pass, faster, less detail.

Both do **text-to-video and image-to-video**: in **Inputs**, turn on "use image input" and load the first frame in
Load Image for image-to-video. Leave **"LTX API key" empty** (a key would send the prompt to LTX's hosted encoder; the
pod has no egress anyway). With 94 GB, raise the decode tile size in the Decode notes for speed (the defaults are tuned
for smaller GPUs).

### 7. Get the videos out

- In ComfyUI: the Queue / Assets panel, open the result, **Download** (MP4 with audio).
- Or with the user cluster's kubeconfig:
  `kubectl -n ltx-comfyui cp <pod>:/data/output ./ltx-output`
- Everything is on the app's volume (`/data/output`), kept across restarts and new versions; the volume is kept when
  the app is removed (`persistence.keep`).

## Limits and expected time on the target GPU

- **Frames** `8n + 1`, **width and height** multiples of 32 (model card). Workflow defaults: 960 x 544, 24 fps,
  5 s (121 frames); the two-stage graph outputs 1920 x 1088. LTX-2.5 goes up to 50 fps and native 4K (Comfy); the
  longest clip for the open weights is not stated: keep teaser shots at 5 to 10 s and cut them together.
- **GPU memory**: LTX docs say 32 GB minimum, A100 80 GB / H100 recommended; these bf16 workflows load a 42 GB
  transformer and a 26 GB text encoder, hence the 80 GiB minimum. A 47 GB slice would need the int8-convrot files
  (`*-comfy-int8-convrot.safetensors`, not in this manifest) and edited loaders.
- **Time (not measured yet)**: the only official figure is 10 s of 720p in 6.8 s on 2 x GB200. On one H100 NVL, expect
  the first run to spend 1 to 3 minutes loading about 70 GiB of weights, then on the order of a minute or two per 5 s
  two-stage clip; measure it on the first run and write it here.

## Licences: read before using a clip

- **LTX-2.5 weights, VAEs and Gemma 12B encoder: LTX-2.x Community License Agreement** (2026-08-11, amended
  2026-11-11; <https://github.com/Lightricks/LTX-2/blob/main/LICENSE-2_x>). Free commercial use only for an entity
  (with its affiliates) under **US$10 million annual revenue**; above that a paid commercial licence from Lightricks is
  needed, and without it use is limited to testing and evaluation, not a published teaser. Lightricks claims no rights
  in outputs. You must keep notices, pass the licence on with any redistribution, not remove watermarks or provenance
  features, and meet the EU AI Act transparency duties.
- **Acceptable Use Policy** (Attachment A): label the clip as **AI-generated**; no likeness of a real person without
  consent; and **no use for "military, warfare, nuclear industries or applications, weapons development"** (item 17):
  have legal review this against the product and its defence market before publishing.
- **ComfyUI-LTXVideo nodes** and the **workflows**: the LTX-2 Community License (their repository's LICENSE).
- **ComfyUI**: GPL-3.0. Running the image internally is fine; giving the image to a third party carries GPL source
  obligations. Nothing of it is linked into IntEdge.
- **Gemma 4 E2B prompt enhancer** (`Comfy-Org/gemma-4`): Apache-2.0.

## Security notes

- Image: no package manager, ComfyUI-Manager removed, `--offline` (ComfyUI's restrictive Content-Security-Policy and no
  partner API nodes), `HF_HUB_OFFLINE`, non-root (uid 10001), read-only root filesystem, all capabilities dropped,
  seccomp RuntimeDefault, no service account token.
- Network: ingress to port 8188 only; **no egress** unless the fallback fetch is on.
- Models: from the registry, read-only and verified by the platform; from the fallback, pinned commit and SHA-256.
- Supply chain: base images by digest, sources by commit (checked after the fetch), 113 packages by version and
  SHA-256. `tools/validate.py` checks all of it, and the workflows against `workflows/SHA256SUMS`.

## Checks run on this repository

`python3 -I tools/validate.py`; `helm lint --strict chart` with an image set; `helm template` with and without the
fallback, validated against the Kubernetes API schema (`kubectl create --dry-run=client --validate=strict`); the
fallback fetch's offline test (registry skip, verified skip, a tampered file refused); the Dockerfile's source stage
built (both commits fetched and checked). Not done: the full image build and a run on a GPU.
