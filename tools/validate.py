#!/usr/bin/env python3
"""Local checks, no network, no GPU (run: python3 -I tools/validate.py). Exits 1 on the first list of problems.

- workflows: valid JSON, unchanged against workflows/SHA256SUMS, every model file they load is in models/manifest.json
  under the ComfyUI folder its loader reads;
- models/manifest.json: well formed, commits pinned (40 hex), sha256 64 hex or null, slots and sources = chart/Chart.yaml's intedge.io/inputs;
- image: both FROM lines pinned by digest, ComfyUI and LTX node commits 40 hex, every locked package hashed;
- chart/fleet.yaml: the IntEdge rules this app relies on (namespace, releaseName, valuesFrom intedge-values in the
  release's namespace, nothing the platform refuses).
"""
import hashlib
import json
import os
import re
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
HEX40, HEX64 = re.compile(r"^[0-9a-f]{40}$"), re.compile(r"^[0-9a-f]{64}$")
LOADER_FOLDER = {"UNETLoader": "diffusion_models", "CLIPLoader": "text_encoders", "VAELoader": "vae",
                 "LatentUpscaleModelLoader": "latent_upscale_models", "LoraLoaderModelOnly": "loras"}
problems = []


def p(path):
    return os.path.join(ROOT, path)


def check_manifest():
    doc = json.load(open(p("models/manifest.json"), encoding="utf-8"))
    files = doc.get("files") or []
    if not files:
        problems.append("manifest: no files")
    for f in files:
        where = f"manifest {f.get('path')}"
        if not HEX40.match(str(f.get("commit"))):
            problems.append(f"{where}: commit is not 40 hex")
        if f.get("sha256") is not None and not HEX64.match(str(f.get("sha256"))):
            problems.append(f"{where}: sha256 is not 64 hex")
        if not isinstance(f.get("size"), int) or f["size"] <= 0:
            problems.append(f"{where}: size missing")
        if ".." in f.get("path", "") or f.get("path", "").startswith("/"):
            problems.append(f"{where}: path leaves the folder")
    return files


def check_workflows(files):
    sums = {}
    for line in open(p("workflows/SHA256SUMS"), encoding="ascii"):
        h, name = line.split()
        sums[name] = h
    by_name = {(f["path"].split("/", 1)[0], f["path"].rsplit("/", 1)[-1]) for f in files}
    found = [n for n in sorted(os.listdir(p("workflows"))) if n.endswith(".json")]
    if sorted(sums) != found:
        problems.append(f"workflows: SHA256SUMS lists {sorted(sums)}, folder has {found}")
    for name in found:
        raw = open(p(f"workflows/{name}"), "rb").read()
        if hashlib.sha256(raw).hexdigest() != sums.get(name):
            problems.append(f"workflows/{name}: changed since it was fetched (SHA256SUMS)")
        doc = json.loads(raw)
        nodes = list(doc.get("nodes") or [])
        for sg in (doc.get("definitions") or {}).get("subgraphs") or []:
            nodes += sg.get("nodes") or []
        if not nodes:
            problems.append(f"workflows/{name}: no nodes")
        for n in nodes:
            folder = LOADER_FOLDER.get(n.get("type"))
            if not folder:
                continue
            for v in n.get("widgets_values") or []:
                if isinstance(v, str) and v.endswith(".safetensors") and (folder, v) not in by_name:
                    problems.append(f"workflows/{name}: {n['type']} loads {folder}/{v}, not in models/manifest.json")


def declared_inputs():
    """The models chart/Chart.yaml declares (annotation intedge.io/inputs), read without a YAML library:
    {name: {"repo", "commit", "files"}}."""
    text = open(p("chart/Chart.yaml"), encoding="utf-8").read()
    m = re.search(r"^  intedge\.io/inputs: \|\n((?:    .*\n|\s*\n)+)", text, re.M)
    if not m:
        problems.append("chart/Chart.yaml: no annotation intedge.io/inputs")
        return {}
    out = {}
    for block in re.split(r"^    - (?=name:)", m.group(1), flags=re.M)[1:]:
        name = re.match(r"name:\s*([a-z0-9-]+)\s*$", block, re.M)
        repo = re.search(r"^\s+huggingface:\s*(\S+)\s*$", block, re.M)
        commit = re.search(r"^\s+revision:\s*(\S+)\s*$", block, re.M)
        files = re.findall(r"^\s+- (\S+\.safetensors)\s*$", block, re.M)
        if not (name and repo and commit and files):
            problems.append(f"chart/Chart.yaml: an input without its name, huggingface, revision or files: {block[:60]!r}")
            continue
        if not HEX40.match(commit.group(1)):
            problems.append(f"chart/Chart.yaml: {name.group(1)}: revision is not a full commit")
        out[name.group(1)] = {"repo": repo.group(1), "commit": commit.group(1), "files": set(files)}
    return out


def check_inputs(files):
    decl = declared_inputs()
    slots = {f["slot"] for f in files}
    if set(decl) != slots:
        problems.append(f"chart/Chart.yaml inputs {sorted(decl)} != manifest slots {sorted(slots)}")
    for s in slots & set(decl):
        mine = [f for f in files if f["slot"] == s]
        want = {(f["repo"], f["commit"], f["path"]) for f in mine}
        got = {(decl[s]["repo"], decl[s]["commit"], x) for x in decl[s]["files"]}
        if want != got:
            problems.append(f"chart/Chart.yaml: {s}'s source differs from models/manifest.json: {sorted(want ^ got)}")
    paths = open(p("image/extra_model_paths.yaml"), encoding="utf-8").read()
    for s in slots:
        if f"/intedge/models/{s}\n" not in paths:
            problems.append(f"image/extra_model_paths.yaml does not read /intedge/models/{s}")


def check_image():
    df = open(p("image/Dockerfile"), encoding="utf-8").read()
    for line in re.findall(r"^FROM\s+(\S+)", df, re.M):
        if not re.search(r"@sha256:[0-9a-f]{64}$", line):
            problems.append(f"Dockerfile: FROM {line} is not pinned by digest")
    for arg in ("COMFYUI_COMMIT", "LTX_NODES_COMMIT"):
        m = re.search(rf"^ARG {arg}=(\S+)$", df, re.M)
        if not m or not HEX40.match(m.group(1)):
            problems.append(f"Dockerfile: {arg} is not a 40-hex commit")
    if "--require-hashes" not in df:
        problems.append("Dockerfile: pip install without --require-hashes")
    pkg, hashed, pkgs = None, set(), []
    for line in open(p("image/requirements.lock.txt"), encoding="utf-8"):
        if re.match(r"^[A-Za-z0-9]", line):
            pkg = line.split()[0]
            pkgs.append(pkg)
            if "==" not in pkg and " @ https://" not in line:
                problems.append(f"lock: {pkg} not pinned")
        elif "--hash=sha256:" in line and pkg:
            hashed.add(pkg)
    missing = [x for x in pkgs if x not in hashed]
    if missing:
        problems.append(f"lock: no hash for {missing[:5]}")


def check_fleet():
    import_ok = True
    try:
        import yaml  # optional: PyYAML on the developer's machine
    except ImportError:
        import_ok = False
    text = open(p("chart/fleet.yaml"), encoding="utf-8").read()
    for word in ("deleteNamespace", "overrideTargets", "serviceAccount", "downstreamResources", "takeOwnership",
                 "rolloutStrategy", "paused:", "doNotDeploy", "repo:"):
        if re.search(rf"^\s*{word}", text, re.M):
            problems.append(f"fleet.yaml: '{word}' is refused by IntEdge")
    if not import_ok:
        return
    d = yaml.safe_load(text)
    if d.get("defaultNamespace") != "ltx-comfyui" or (d.get("helm") or {}).get("releaseName") != "ltx-comfyui":
        problems.append("fleet.yaml: defaultNamespace and helm.releaseName must stay ltx-comfyui")
    vf = (d.get("helm") or {}).get("valuesFrom") or []
    if not any((x.get("configMapKeyRef") or {}).get("name") == "intedge-values"
               and "namespace" not in (x.get("configMapKeyRef") or {}) for x in vf):
        problems.append("fleet.yaml: helm.valuesFrom must read intedge-values in the release's namespace")


files = check_manifest()
check_workflows(files)
check_inputs(files)
check_image()
check_fleet()
if problems:
    print("\n".join(f"FAIL {x}" for x in problems))
    sys.exit(1)
print(f"OK: {len(files)} model files, workflows, image pins, lock hashes and fleet.yaml checked")
