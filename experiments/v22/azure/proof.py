"""Run on the controller of a disposable three-VM K3s lab with images preloaded."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
from urllib.request import Request, urlopen, build_opener, ProxyHandler

NS = "fw-proof"


def call(*args, data=None):
    return subprocess.check_output(["k3s","kubectl",*args],input=data,text=True,timeout=340)


def check_nodes(nodes):
    if len(nodes) != 3:
        raise ValueError("expected three nodes")
    uuids = set()
    for node in nodes:
        status = node["status"]
        if not any(c["type"] == "Ready" and c["status"] == "True" for c in status["conditions"]):
            raise ValueError("node unavailable")
        info = status["nodeInfo"]
        if "k3s" not in info["kubeletVersion"] or not info["systemUUID"]:
            raise ValueError("K3s VM identity required")
        uuids.add(info["systemUUID"].lower())
        images = {n.rsplit("/",1)[-1] for image in status["images"] for n in image["names"]}
        if not {"fw-api:proof","fw-worker:proof","fw-model:proof","redis:7.4-alpine"} <= images:
            raise ValueError("preload all lab images on each VM")
    if len(uuids) != 3:
        raise ValueError("VM IDs must be distinct")


def internal_manifest():
    raw = (Path(__file__).resolve().parents[3]/"scale/ha/lab.yaml").read_text()
    port = "    nodePort: 30090\n  type: NodePort"
    if raw.count(port) != 1:
        raise ValueError("review manifest changes")
    raw = raw.replace(port,"  type: ClusterIP")
    if any(x in raw for x in ("NodePort","nodePort:","LoadBalancer","externalIPs:","hostNetwork:")):
        raise ValueError("unexpected external service")
    return raw


def judge(row):
    refs = row.get("refs") or []
    return (row.get("commits") == row.get("calls") == 1 and row.get("status") == "answered"
            and row.get("tokens",0)>0 and "change:2" in refs and any(x.startswith("log:") for x in refs)
            and any("504" in p["text"] for p in row["points"]))


def verify(base, token):
    opener = build_opener(ProxyHandler({}))
    def post(path, data):
        req = Request(base+path,data=json.dumps(data).encode(),headers={"x-lab":token,"Content-Type":"application/json"})
        with opener.open(req,timeout=10) as r:
            return r.status,json.load(r)
    job = dict(id=secrets.token_hex(16),client=secrets.token_hex(16),q=0,type="model")
    start = time.monotonic()
    if post("/submit",job)[0] != 202 or not post("/submit",job)[1].get("duplicate"):
        raise RuntimeError("admission or idempotency failed")
    while time.monotonic()-start < 150:
        code,row = post("/result",dict(id=job["id"],wait=2500))
        if code == 200:
            if not judge(row):
                raise RuntimeError("quality or unique commit failed")
            return {k:row[k] for k in ("worker","attempts","commits","status","tokens","calls","refs","ms")}
        if code != 202:
            raise RuntimeError(code)
    raise TimeoutError("agent job")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh-disposable-cluster",action="store_true",required=True)
    parser.parse_args()
    if os.environ.get("KUBECONFIG"):
        raise RuntimeError("only local K3s controller allowed")
    raw = internal_manifest()
    nodes = json.loads(call("get","nodes","-o","json"))["items"]
    check_nodes(nodes)
    # Creation must fail if this namespace already exists. Never adopt, delete or overwrite it.
    call("create","namespace",NS)
    token = secrets.token_hex(32)
    call("-n",NS,"create","secret","generic","proof-auth","--from-file=token=/dev/stdin",data=token)
    call("create","-f","-",data=raw)
    for app in ["sts/broker","sts/sentinel","deploy/api","deploy/worker","deploy/model"]:
        call("-n",NS,"rollout","status",app,"--timeout=300s")
    pods = json.loads(call("-n",NS,"get","pods","-o","json"))["items"]
    mapping = {p["metadata"]["name"]:p["spec"]["nodeName"] for p in pods}
    if len(set(mapping.values())) != 3:
        raise ValueError("incomplete spread")
    api = call("-n",NS,"get","svc","api","-o","jsonpath={.spec.clusterIP}").strip()
    print(json.dumps(dict(pods=mapping,probe=verify("http://"+api+":9090",token)),indent=2))


if __name__ == "__main__":
    main()
