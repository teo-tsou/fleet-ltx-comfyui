"""The FALLBACK model fetch: run once as an init container when the platform's model registry does not provide the
models (chart value models.download.enabled). Standard library only.

For every file of /opt/ltx/manifest.json:
  1. provided by the registry (/intedge/models/<slot>/<path>, the platform verified it against its signed record): skip;
  2. already in the volume (/data/models/<path>) and its recorded sha256 is the expected one: skip;
  3. else fetch https://huggingface.co/<repo>/resolve/<commit>/<path> (the COMMIT, never a branch), streaming into
     <file>.part with resume, size capped, SHA-256 computed on the way, and the file only appears under its name when the
     hash equals the expected one. A mismatch deletes the partial file and fails.
The expected sha256 is the manifest's; when the manifest has none (a gated repository hides it from anonymous callers),
Hugging Face's own LFS record of that file AT THAT COMMIT is read over verified TLS; no record, no file.

Security: TLS verified (system CAs); https only; every host, the first and each redirect's, must be one of ALLOWED_HOSTS;
the token (optional, for gated repositories) is read from a mounted Secret file, sent only to huggingface.co and never on
a redirect (urllib's unredirected header), never logged. Any failure exits 1 with the reason: the pod waits in Init and
Kubernetes retries with back-off, so ComfyUI never starts on a partial or unverified file.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

MANIFEST = os.environ.get("LTX_MANIFEST", "/opt/ltx/manifest.json")
DEST = os.environ.get("LTX_MODELS_DIR", "/data/models")
REGISTRY = os.environ.get("LTX_REGISTRY_DIR", "/intedge/models")
TOKEN_FILE = os.environ.get("HF_TOKEN_FILE", "/run/secrets/hf/token")
ENDPOINT = "https://huggingface.co"
ALLOWED_HOSTS = {"huggingface.co", "cdn-lfs.hf.co", "cdn-lfs-us-1.hf.co", "cdn-lfs-eu-1.hf.co",
                 "cas-bridge.xethub.hf.co"}
CHUNK = 8 * 1024 * 1024
FREE_MARGIN = 2 * 1024 ** 3
ONLY = {s for s in os.environ.get("LTX_FETCH_SLOTS", "").split(",") if s}   # empty = every slot


def log(msg: str) -> None:
    print(f"[fetch-models] {msg}", flush=True)


def _host_ok(url: str) -> bool:
    u = urllib.parse.urlsplit(url)
    return u.scheme == "https" and (u.hostname or "") in ALLOWED_HOSTS


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _host_ok(newurl):
            raise urllib.error.URLError(f"redirect to a host that is not allowed: {urllib.parse.urlsplit(newurl).hostname}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_CTX = ssl.create_default_context()
_OPENER = urllib.request.build_opener(urllib.request.HTTPSHandler(context=_CTX), _Redirects())


def _token():
    try:
        with open(TOKEN_FILE, encoding="utf-8") as f:
            t = f.read().strip()
        return t or None
    except FileNotFoundError:
        return None


def _request(url: str, token, extra=None, data=None) -> urllib.request.Request:
    if not _host_ok(url):
        raise ValueError(f"not an allowed https host: {url}")
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "ltx-comfyui-fetch/1", **(extra or {})})
    if token and urllib.parse.urlsplit(url).hostname == "huggingface.co":
        req.add_unredirected_header("Authorization", f"Bearer {token}")
    return req


def _valid_sha(v) -> bool:
    return isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdef" for c in v)


def expected_sha256(item: dict, token):
    if item.get("sha256"):
        return item["sha256"]
    url = f"{ENDPOINT}/api/models/{item['repo']}/paths-info/{item['commit']}"
    body = urllib.parse.urlencode({"paths": item["path"]}).encode()
    try:
        with _OPENER.open(_request(url, token, {"Content-Type": "application/x-www-form-urlencoded"}, body),
                          timeout=60) as r:
            info = json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Hugging Face refused the file record of {item['repo']} ({e.code}): "
                           + ("accept the licence on huggingface.co and give a read-only token (Secret hf-token)"
                              if e.code in (401, 403) else "try again later")) from None
    for entry in info if isinstance(info, list) else []:
        lfs = entry.get("lfs") or {}
        if entry.get("path") == item["path"] and _valid_sha(lfs.get("oid")) and lfs.get("size") == item["size"]:
            return lfs["oid"]
    raise RuntimeError(f"no usable sha256 for {item['repo']}/{item['path']} at {item['commit'][:12]} "
                       "(gated: accept the licence and give a read-only token)")


def _hash_file(path: str, limit=None):
    h, n = hashlib.sha256(), 0
    with open(path, "rb") as f:
        while True:
            b = f.read(CHUNK if limit is None else min(CHUNK, limit - n))
            if not b:
                break
            h.update(b)
            n += len(b)
            if limit is not None and n >= limit:
                break
    return h, n


def fetch(item: dict, token) -> None:
    rel = os.path.normpath(item["path"])
    if rel.startswith("..") or os.path.isabs(rel):
        raise ValueError(f"bad path in the manifest: {item['path']}")
    provided = os.path.join(REGISTRY, item["slot"], rel)
    if os.path.isfile(provided) and os.path.getsize(provided) == item["size"]:
        log(f"{rel}: provided by the model registry ({item['slot']}), not fetched")
        return
    target = os.path.join(DEST, rel)
    want = expected_sha256(item, token)
    if os.path.isfile(target):
        # re-hashed at every start (a few minutes for ~76 GiB): the volume is writable by the app, so a file is
        # trusted only for what it holds now, never for a note left beside it
        if os.path.getsize(target) == item["size"] and _hash_file(target)[0].hexdigest() == want:
            log(f"{rel}: present, sha256 checked")
            return
        log(f"{rel}: present but not the expected file: fetched again")
        os.remove(target)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    part = target + ".part"
    have = os.path.getsize(part) if os.path.isfile(part) else 0
    if have > item["size"]:
        os.remove(part)
        have = 0
    free = shutil.disk_usage(os.path.dirname(target)).free
    if free < item["size"] - have + FREE_MARGIN:
        raise RuntimeError(f"not enough room for {rel}: {free // 1024 ** 3} GiB free, "
                           f"{(item['size'] - have) // 1024 ** 3 + 2} GiB needed (raise persistence.size)")
    h, _ = _hash_file(part, have) if have else (hashlib.sha256(), 0)
    url = f"{ENDPOINT}/{item['repo']}/resolve/{item['commit']}/{urllib.parse.quote(item['path'])}"
    headers = {"Range": f"bytes={have}-"} if have else {}
    log(f"{rel}: fetching {item['size'] / 1024 ** 3:.1f} GiB from {item['repo']}@{item['commit'][:12]}"
        + (f" (resuming at {have / 1024 ** 3:.1f} GiB)" if have else ""))
    t0, n = time.time(), have
    try:
        with _OPENER.open(_request(url, token, headers), timeout=120) as r:
            if have and r.status != 206:
                h, n = hashlib.sha256(), 0       # the server ignored the range: start over
                mode = "wb"
            else:
                mode = "ab" if have else "wb"
            with open(part, mode) as out:
                while True:
                    b = r.read(CHUNK)
                    if not b:
                        break
                    n += len(b)
                    if n > item["size"]:
                        raise RuntimeError(f"{rel}: larger than the {item['size']} bytes recorded")
                    h.update(b)
                    out.write(b)
                    if n % (2 * 1024 ** 3) < CHUNK:
                        rate = (n - have) / max(time.time() - t0, 1) / 1024 ** 2
                        log(f"{rel}: {n / 1024 ** 3:.1f} / {item['size'] / 1024 ** 3:.1f} GiB ({rate:.0f} MiB/s)")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{rel}: Hugging Face answered {e.code}"
                           + (": accept the licence on huggingface.co and give a read-only token (Secret hf-token)"
                              if e.code in (401, 403) else "")) from None
    if n != item["size"]:
        raise RuntimeError(f"{rel}: {n} bytes received, {item['size']} expected (resumes at the next try)")
    if h.hexdigest() != want:
        os.remove(part)
        raise RuntimeError(f"{rel}: sha256 {h.hexdigest()} is not the expected {want}: deleted")
    os.replace(part, target)
    log(f"{rel}: verified (sha256 {want[:12]}…)")


def main() -> int:
    with open(MANIFEST, encoding="utf-8") as f:
        items = [i for i in json.load(f)["files"] if not ONLY or i["slot"] in ONLY]
    token = _token()
    failed = []
    for item in items:
        try:
            fetch(item, token)
        except Exception as e:  # noqa: BLE001 - every failure is reported with its reason, never a secret
            failed.append(item["path"])
            log(f"FAILED {item['path']}: {e}")
    if failed:
        log(f"{len(failed)} file(s) not ready: ComfyUI waits; Kubernetes retries this step")
        return 1
    log("all models ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
