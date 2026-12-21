"""Runs only on the ephemeral lab controller. Never print the disposable key."""
import base64
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path("experiments/v22/azure").resolve()))
from proof import call, verify, NS


def get(*args):
    return json.loads(call("-n", NS, "get", *args, "-o", "json"))


if __name__=="__main__":
    pods=get("pods")["items"]
    if sys.argv[1]=="target":
        candidates=[p["spec"]["nodeName"] for p in pods if p["metadata"]["labels"]["app"]=="worker"
                    and p["spec"]["nodeName"] in ("fw1","fw2")]
        print(sorted(candidates)[0])
    elif sys.argv[1]=="probe":
        token=base64.b64decode(get("secret","proof-auth")["data"]["token"]).decode()
        host=get("service","api")["spec"]["clusterIP"]
        print(json.dumps(verify("http://"+host+":9090",token)))
    elif sys.argv[1]=="healthy":
        active=[p for p in pods if not p["metadata"].get("deletionTimestamp")]
        if len(active)!=12 or not all(any(c["type"]=="Ready" and c["status"]=="True"
                                      for c in p["status"]["conditions"]) for p in active):
            sys.exit(1)
    else:
        raise ValueError("unknown check")
