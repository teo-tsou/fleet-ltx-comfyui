# LTX video on victoria: the steps, in order (2026-12-04)

State when written: image ghcr.io/teo-tsou/ltx-comfyui@sha256:e9735a46… pushed; repo teo-tsou/fleet-ltx-comfyui at v0.1.0,
signed with the SSH key "ltx-comfyui publisher (victoria)" (private key ~/.ssh/ltx-publisher on victoria); models are
fetched once from Hugging Face into the app's volume (fleet.yaml models.download.enabled: true).

1. **Make the image public** (once): github.com/users/teo-tsou/packages/container/ltx-comfyui/settings ›
   Change visibility › Public. Check: an anonymous pull must work.
2. **Hugging Face** (once): sign in, open https://huggingface.co/Lightricks/LTX-2.5, accept the licence (gated,
   auto-approved). Create a **read-only** token (Settings › Access Tokens › Read). Keep it for step 7.
3. **GPU user cluster** (only after Claude says the user-cluster fix is live and its smoke test passed): delete the
   failed `edge-gpu-cluster`, then Deploy cluster: site notre-dame-edge; control plane 1 node 4 vCPU / 8 GiB / 40 GiB;
   `workers` 1 node 16 vCPU / 128 GiB / 300 GiB with 1 NVIDIA H100 NVL (on the workers pool; Clear the GPU in the
   Hardware step if also picked there); disk copies 1. Wait for Active (about 10 minutes, then the GPU driver).
4. **Repository** (once): Edge apps › Repositories: connect `https://github.com/teo-tsou/fleet-ltx-comfyui`
   (it is private: use a GitHub read-only token or deploy key, as the dialog asks).
5. **Add Edge App**: name `LTX video (ComfyUI)`, category AI; Source: that repository, branch `main`, Version `v0.1.0`.
   When asked to trust the signer, add this key as the app's publisher (that app only):
   `ecdsa-sha2-nistp256 AAAAE2VjZHNhLXNoYTItbmlzdHAyNTYAAAAIbmlzdHAyNTYAAABBBESP8dwwNefEYSmM7p4c2INao3hsgE/O6L6Q1kwh4yppmyuXGdmITLdJ7aX+rUy3iS7NlTmdsWmQh4t/lFwjKBA= ltx-comfyui publisher (victoria)`
   Hardware: Needs a GPU, at least 80 GiB GPU memory, CPU 8, memory 48 GiB. Integration: Exposes a web UI, port 8188,
   namespace `ltx-comfyui`, service `ltx-comfyui`. Create.
6. **Deploy** it to `edge-gpu-cluster`, size Whole GPU (94 GB). No models to attach (they are fetched).
7. **The Hugging Face token for the one-time fetch**: on the cluster's page download its kubeconfig, save your HF
   read-only token in a file (not on the command line), then:
   `kubectl --kubeconfig <file> -n ltx-comfyui create secret generic hf-token --from-file=token=<token file>`
   and delete the waiting pod once (`kubectl … -n ltx-comfyui delete pod -l app.kubernetes.io/name=ltx-comfyui`).
   The first fetch moves about 76 GiB; ComfyUI starts only when every file's SHA-256 matches.
8. **Open ComfyUI** from the app's "Open UI". The text-to-video and image-to-video workflows are pre-loaded
   (Workflows menu). Videos land in the app's volume; download them from ComfyUI's output view.

Licence reminders: free commercial use under US$10M annual revenue; label the clip as AI-generated; the acceptable-use
policy's "military… weapons development" item deserves a read given the defence market.
