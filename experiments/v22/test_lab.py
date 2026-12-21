from pathlib import Path
import csv
import json
import unittest
import yaml

from guard import FamilyGuard
from azure.proof import check_nodes, internal_manifest, judge


class LabTests(unittest.TestCase):
    def test_new_parameter(self):
        guard = FamilyGuard(("io","connection to "+x+" failed") for x in ("a","b","c"))
        self.assertEqual(guard.choose("connection to d failed",[0]),0)
        self.assertIsNone(guard.choose("connection to d closed",[0]))
        self.assertIsNone(guard.choose("connection to d failed",[]))

    def test_status(self):
        guard = FamilyGuard([("http","endpoint returns HTTP 504")])
        self.assertIsNone(guard.choose("endpoint returns HTTP 503",[0]))

    def test_no_overbroad_group(self):
        guard = FamilyGuard(("io",x) for x in ("a b c","d e f","g h i"))
        self.assertIsNone(guard.choose("new failure observed",[0,1,2]))

    def test_output_counts(self):
        results = json.loads(Path("results/loghub.json").read_text())
        for panel,data in results.items():
            with open("results/"+panel+".csv") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(data["timings"]),3)
            self.assertEqual(len({(x["dataset"],x["line"]) for x in rows}),len(rows))
            for name, s in data["counts"].items():
                selected = [x for x in rows if name=="all" or x["dataset"]==name]
                known = [x for x in selected if x["known"]=="1"]
                unknown = [x for x in selected if x["known"]=="0"]
                self.assertEqual((s["known"],s["unknown"]),(len(known),len(unknown)))
                for mode in ("nearest","numeric","family"):
                    self.assertEqual(s[mode],dict(correct=sum(x[mode]=="ok" for x in known),
                        wrong=sum(x[mode]=="err" for x in known),abstained=sum(x[mode]=="-" for x in known),
                        false_accept=sum(x[mode]!="-" for x in unknown)))

    def test_notebook(self):
        cells=json.loads(Path("FiveWhys_GPU.ipynb").read_text())["cells"]
        self.assertEqual("".join(cells[2]["source"]),Path("inference.py").read_text())
        for c in cells:
            if c["cell_type"]=="code":
                compile("".join(l for l in c["source"] if not l.startswith("%")),"lab","exec")

    def test_internal_only(self):
        objects=list(yaml.safe_load_all(internal_manifest()))
        self.assertEqual(len(objects),24)
        for o in objects:
            self.assertEqual(o["metadata"]["namespace"],"fw-proof")
            if o["kind"]=="Service":
                self.assertEqual(o["spec"].get("type","ClusterIP"),"ClusterIP")

    def test_vm_identity(self):
        nodes = [{"status":{"conditions":[{"type":"Ready","status":"True"}],
                "nodeInfo":{"kubeletVersion":"v1.33.2+k3s1","systemUUID":i},
                "images":[{"names":["docker.io/library/"+s]} for s in
                          ("fw-worker:proof","fw-model:proof","fw-api:proof","redis:7.4-alpine")]}}
                 for i in ("a","b","c")]
        check_nodes(nodes)
        with self.assertRaises(ValueError):
            check_nodes(nodes[:2]+[nodes[0]])
        nodes[0]["status"]["images"].pop()
        with self.assertRaises(ValueError):
            check_nodes(nodes)

    def test_duplicate_commit(self):
        row=dict(commits=1,calls=1,status="answered",tokens=1,refs=["change:2","log:1"],points=[dict(text="504")])
        self.assertTrue(judge(row))
        self.assertFalse(judge(dict(row,commits=2)))
        self.assertFalse(judge(dict(row,calls=0)))
        self.assertFalse(judge(dict(row,refs=["change:2"])))


if __name__ == "__main__":
    unittest.main()
