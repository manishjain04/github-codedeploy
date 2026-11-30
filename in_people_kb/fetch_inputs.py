#!/usr/bin/env python3
"""Download everything build.py needs from the lake into DIR, so the register can be rebuilt in a fresh session.

  DIR/raw/       research batches   (bronze/in/people/research/<run>/*.json, every run)
  DIR/verify/    check files        (bronze/in/people/checks/*.json)
  DIR/managers/  factsheet extracts (bronze/in/mf/managers/<month>/<house>.json, newest month per house)

Usage: fetch_inputs.py DIR
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import BUCKET, s3


def keys(client, prefix):
    token = None
    while True:
        kw = dict(Bucket=BUCKET, Prefix=prefix, MaxKeys=1000)
        if token:
            kw["ContinuationToken"] = token
        r = client.list_objects_v2(**kw)
        for o in r.get("Contents", []):
            yield o["Key"]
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
    for k in keys(client, "bronze/in/mf/managers/"):
        month, name = k.split("/")[-2:]
        if name not in newest or month > newest[name][0]:
            newest[name] = (month, k)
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
