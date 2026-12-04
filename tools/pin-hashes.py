#!/usr/bin/env python3
"""Fills the sha256 of every file of models/manifest.json that has none (the gated LTX-2.5 repository hides them from
anonymous callers), from Hugging Face's own LFS record at the file's PINNED commit. Run once by someone who accepted the
LTX-2.x licence on huggingface.co, with a READ-ONLY token typed at the prompt (never on the command line, never stored):

    python3 -I tools/pin-hashes.py

Then commit models/manifest.json and rebuild the image: the fallback fetch then checks against hashes pinned in this
repository instead of reading Hugging Face's record at fetch time.
"""
import getpass
import json
import os
import ssl
import sys
import urllib.parse
import urllib.request

MANIFEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "models", "manifest.json")


def main() -> int:
    with open(MANIFEST, encoding="utf-8") as f:
        doc = json.load(f)
    todo = [i for i in doc["files"] if not i.get("sha256")]
    if not todo:
        print("every file already has its sha256")
        return 0
    token = getpass.getpass("Hugging Face read-only token: ").strip()
    ctx = ssl.create_default_context()
    for item in todo:
        url = f"https://huggingface.co/api/models/{item['repo']}/paths-info/{item['commit']}"
        req = urllib.request.Request(url, data=urllib.parse.urlencode({"paths": item["path"]}).encode(),
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        req.add_unredirected_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(req, context=ctx, timeout=60) as r:
            info = json.load(r)
        lfs = next((e.get("lfs") or {} for e in info if e.get("path") == item["path"]), {})
        oid = lfs.get("oid", "")
        if len(oid) != 64 or any(c not in "0123456789abcdef" for c in oid) or lfs.get("size") != item["size"]:
            print(f"{item['path']}: no usable record (licence not accepted for this account?)", file=sys.stderr)
            return 1
        item["sha256"] = oid
        print(f"{item['path']}: {oid}")
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2)
        f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
