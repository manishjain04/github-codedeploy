#!/usr/bin/env python3
"""Download everything build.py needs from the lake into DIR, so the register can be rebuilt in a fresh session.

  DIR/raw/       research batches   (bronze/in/people/research/<run>/*.json, every run)
  DIR/verify/    check files        (bronze/in/people/checks/*.json)
  DIR/managers/  factsheet extracts (bronze/in/mf/managers/<month>/<house>.json, most recently uploaded per house)

Usage: fetch_inputs.py DIR
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import BUCKET, s3


def keys(client, prefix, stamp=False):
    token = None
    while True:
        kw = dict(Bucket=BUCKET, Prefix=prefix, MaxKeys=1000)
        if token:
            kw["ContinuationToken"] = token
        r = client.list_objects_v2(**kw)
        for o in r.get("Contents", []):
            yield (o["Key"], o["LastModified"]) if stamp else o["Key"]
        token = r.get("NextContinuationToken")
        if not token:
            return


def main(root):
    client = s3()
    plan = {}
    latest = {}
    for k in keys(client, "bronze/in/people/research/"):
        run, name = k.split("/")[-2:]
        if name not in latest or run > latest[name][0]:        # a batch re-uploaded on a later run replaces the earlier copy
            latest[name] = (run, k)
    for name, (_, k) in latest.items():
        plan[os.path.join("raw", name)] = k
    for k in keys(client, "bronze/in/people/checks/"):
        plan[os.path.join("verify", os.path.basename(k))] = k
    newest = {}
    # The folder is the document month, or the run month when the source carries none (a website read). A house first
    # read from its website and later from a supplied factsheet therefore has an old file in a LATER folder, so the
    # folder name cannot pick the current file. The build leaves unchanged objects alone, so the upload time can.
    for k, when in keys(client, "bronze/in/mf/managers/", stamp=True):
        month, name = k.split("/")[-2:]
        if name not in newest or (when, month) > newest[name][0]:
            newest[name] = ((when, month), k)
    for name, (_, k) in newest.items():
        plan[os.path.join("managers", name)] = k
    for rel, k in sorted(plan.items()):
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(client.get_object(Bucket=BUCKET, Key=k)["Body"].read())
    print(f"{len(plan)} files into {root}")


if __name__ == "__main__":
    main(sys.argv[1])
