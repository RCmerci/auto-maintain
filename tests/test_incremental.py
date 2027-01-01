"""Exercise reusing a binary across two freezes on the same parent."""

import subprocess

from test_operations import Sandbox, TOOLS, sha


class IncrementalBuild(Sandbox):
    def setUp(self):
        super().setUp()
        self.doc = self.repo / "guide.md"
        self.doc.write_text("old example")
        (self.repo / "source").write_text("patched")
        self.binary = self.root / "app"
        self.binary.write_text("built from patched")
        self.fixture = self.root / "fixture"
        self.fixture.write_text("example input")
        self.inputs = dict(
            platform="macos", target="cli", command="make cli", toolchain=sha(b"compiler"),
            dependencies=sha(b"locked deps"), configuration=sha(b"debug"), environment=sha(b"env"),
        )
        self.first = self.freeze("first")
        self.doc.write_text("new example")
        self.second = self.freeze("second")

    def freeze(self, name):
        pack = self.root / name
        script = TOOLS / "verify-candidate.sh"
        output = subprocess.check_output([script, "freeze", self.base, pack], cwd=self.repo,
                                         text=True, env=self.env)
        tree = output.split()[2]
        checkout = self.root / (name + "-verify")
        self.git("clone", "--quiet", "--no-checkout", self.repo, checkout)
        subprocess.run([script, "materialize", self.base, tree, pack / "candidate.pack"],
                       cwd=checkout, env=self.env, check=True, capture_output=True)
        return dict(root=str(checkout), parent=self.base, tree=tree, inputs=self.inputs,
                    non_build={"guide.md": "docs"}, tests={"example": str(self.fixture)},
                    artifact=str(self.binary))

    def inspect(self, spec, ok=True, **extra):
        return self.cli("verification", "build-inputs", data=dict(spec, **extra), ok=ok)

    def test_only_reviewed_inputs_may_change(self):
        producer = self.inspect(self.first)["build_manifest"]
        updated = self.inspect(self.second, previous=producer)
        self.assertEqual(updated["recheck"], ["guide.md"])
        self.assertEqual(updated["build_manifest"]["build"], sha(self.binary.read_bytes()))
        self.fixture.write_text("different test inputs")
        self.assertEqual(self.inspect(self.second, previous=producer)["recheck"], ["example", "guide.md"])
        for field in self.inputs:
            with self.subTest(field=field):
                self.inspect(self.second, inputs=dict(self.inputs, **{field: sha(b"changed")}),
                             previous=producer, ok=False)
        self.inspect(self.second, previous=producer, non_build={"guide.md":"test"}, ok=False)
        (self.repo / "source").write_text("changed after build")
        third = self.freeze("third")
        self.inspect(third, previous=producer, ok=False)
        self.inspect(third, previous=producer, non_build={"guide.md":"docs", "source":"test"}, ok=False)
        self.inspect(self.second, previous=producer, tree=self.first["tree"], ok=False)
        self.binary.write_text("different artifact")
        self.inspect(self.second, previous=producer, ok=False)

    def register(self, cycle, spec, case):
        def save(name, kind, **fields):
            self.cli("leader", "run-manifest", "record", self.run, name + cycle,
                     data=dict(kind=kind, cycle=cycle, **fields))
        save("idea", "opportunity", item="help", area="cli", mode="bugfix", priority="normal",
             status="candidate", change_kind="maintenance", revision=self.base, evidence="broken example")
        save("plan", "checklist", item="help", cases={case:"reader"+cycle},
             timing_sensitive=False, parent=self.base)
        save("writer", "task", phase="implement", item="help", agent="writer"+cycle)
        save("freeze", "freeze", item="help", implementer="writer"+cycle, parent=self.base,
             tree=spec["tree"], index=self.git("rev-parse", "HEAD^{tree}"),
             paths=["source","guide.md"], digest=sha(b"reviewed"), evidence="review.diff")
        save("reader", "task", phase="verify", item="help", agent="reader"+cycle)

    def test_new_checklist_needs_its_own_result_and_covers_the_delta(self):
        self.register("01", self.first, "smoke")
        producer = self.inspect(self.first)["build_manifest"]
        result = dict(task="reader01", parent=self.base, tree=self.first["tree"],
                      build=producer["build"], build_manifest=producer,
                      verdict="pass", evidence="reader01/smoke")
        self.cli("leader", "record-result", self.run, "01", "smoke", "source", data=result)
        self.register("02", self.second, "example")
        current = self.inspect(self.second, previous=producer)["build_manifest"]
        observed = dict(result, task="reader02", tree=self.second["tree"], build_manifest=current,
                        reused_from="source", evidence="reader02/example", recheck={"guide.md":"example"},
                        impact="Only the example changed. Run it against the checked binary.")
        cmd = ("leader", "record-result", self.run, "02", "example", "current")
        for invalid in (result, dict(observed, build_manifest=producer), dict(observed, recheck={}),
                        dict(observed, recheck={"guide.md":"smoke"}), dict(observed, impact=""),
                        dict(observed, evidence=result["evidence"]), dict(observed, reused_from="missing"),
                        dict(observed, build_manifest=dict(current, source=sha(b"changed")))):
            self.cli(*cmd, data=invalid, ok=False)
        proof = dict(kind="verification", cycle="02", item="help", parent=self.base,
                     candidate=self.second["tree"], verified=self.second["tree"],
                     implementer="writer02", verifier="reader02", verdict="pass",
                     evidence="reader02/report", user_perceptible=True,
                     app_checks=[dict(platform="cli", reason="The example uses the command line.",
                                      data="synthetic", steps="Run the edited example.",
                                      expected="Print usage", observed="Printed usage",
                                      evidence="reader02/example", verdict="pass")])
        accept = ("leader", "run-manifest", "record", self.run, "proof")
        self.cli(*accept, data=proof, ok=False)
        self.cli(*cmd, data=observed)
        self.cli(*accept, data=proof)
        self.assertEqual(self.cli("leader", "run-manifest", "show", self.run)["events"]["current"]["tree"],
                         self.second["tree"])
