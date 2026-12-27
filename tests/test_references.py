"""Exercise the public run protocol using its documented JSON inputs."""

import json
import re
import unittest

from comparison_fixture import comparison, uv_env
from test_operations import TOOLS, Sandbox

ROOT = TOOLS.parents[2]
GUIDES = TOOLS.parent / "references"


def examples(name):
    guide = (GUIDES / name).read_text()
    return [json.loads(s) for s in re.findall(r"\x60{3}json\n(.*?)\n\x60{3}", guide, flags=re.DOTALL)]


class ReferenceChecks(unittest.TestCase):
    def test_local_links_and_json(self):
        for doc in [ROOT / "README.md", *(ROOT / "docs").glob("*.md"), *(ROOT / "skills").rglob("*.md")]:
            for target in re.findall(r"\]\(([^)]+)\)", doc.read_text()):
                if "://" in target or target in ("./search.png", "./cancel.mp4"):
                    continue
                filename, _, anchor = target.partition("#")
                file = (doc.parent / filename).resolve() if filename else doc
                self.assertTrue(file.exists(), (doc, target))
                if anchor:
                    headings = [
                        re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
                        for h in re.findall(r"^#+ (.+)$", file.read_text(), re.MULTILINE)
                    ]
                    self.assertIn(anchor, headings, str(doc))
        for guide in GUIDES.glob("*.md"):
            examples(guide.name)


class DocumentedFlow(Sandbox):
    def test_documented_proof_and_private_journal(self):
        self.env.update(uv_env())
        self.env["XDG_STATE_HOME"] = str(self.root / "example")
        journal = self.root / "example/auto-maintain/runs/demo"
        context, *events = examples("run-tools.md")
        self.cli("leader", "run-manifest", "init", journal, data=context)

        def save(key, event):
            self.cli("leader", "run-manifest", "record", journal, key, data=event)

        save("vm-grant", examples("publication.md")[0])
        save("case", next(e for e in events if e["kind"] == "opportunity" and e["status"] == "candidate"))
        save("checks", next(e for e in events if e["kind"] == "checklist"))
        assignments = examples("execution.md")
        reader = next(e for e in assignments if e.get("phase") == "investigate")
        timing = next(e for e in events if "diagnosis" in e)
        writer = dict(reader, phase="implement", task="02-writer", cycle="02",
                      paths=["src/search"], capture="none", scope="Fix the request generation guard")
        prompt = self.cli("leader", "worker", journal, "brief", data=writer)["brief"]
        self.assertIn(timing["diagnosis"]["cause"], prompt)
        save("02-writer", dict(kind="task", cycle="02", phase="implement", item="cancel-search", agent="writer"))
        save("02-frozen", next(e for e in events if e["kind"] == "freeze"))
        save("02-reader", dict(kind="task", cycle="02", phase="verify", agent="reader", capture="recordings"))
        result = next(e for e in events if e["kind"] == "result")
        item, digest = comparison(self.root, "cancel", "02-reader", "02", ".mp4")
        result["comparison_sha256"] = digest
        fields = {"kind", "cycle", "case"}
        observed = {key: value for key, value in result.items() if key not in fields}
        record = ("leader", "record-result", journal, "02", result["case"], "02-result")
        before = (journal / "run.json").read_bytes()
        stale = {k: v for k, v in observed.items() if k not in ("task", "parent", "tree")}
        self.cli(*record, data=dict(stale, build="desktop-01", evidence="01-reader/report"), ok=False)
        for field, wrong in (("task", "01-reader"), ("parent", "d" * 40), ("tree", "e" * 40)):
            self.cli(*record, data=dict(observed, **{field: wrong}), ok=False)
            self.cli(*record, data={k: v for k, v in observed.items() if k != field}, ok=False)
        self.assertEqual((journal / "run.json").read_bytes(), before)
        self.cli(*record, data=observed)
        saved = self.cli("leader", "run-manifest", "show", journal)
        self.assertEqual(saved["events"]["02-result"], result)
        proof = next(e for e in events if e["kind"] == "verification")
        proof["comparisons"]["cancel"] = item
        save("02-proof", proof)
        save(
            "02-accepted", next(e for e in events if e["kind"] == "opportunity" and e["status"] == "improved")
        )
        self.assertEqual(self.cli("leader", "plan", journal)["unpublished"], ["cancel-search"])
        self.assertTrue(self.cli("leader", "worker", journal, "brief", data=reader)["brief"])
