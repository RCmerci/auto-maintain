"""Check worker ownership, recorded obligations and agent-supplied decisions."""

import re
from pathlib import PurePosixPath

from constraints import label, oid, platform_key, relative, require, ssh_source, text_field
from verification import build_delta, validate_manifest


def checkout_key(task):
    identity = task.get("checkout_identity")
    require(
        isinstance(identity, dict)
        and identity.get("checkout") == task.get("repo")
        and type(identity.get("device")) is int
        and type(identity.get("inode")) is int,
        "Inspect both VM checkouts before overlapping readers and writers",
    )
    return identity["device"], identity["inode"]


def claim(tasks, event):
    require(
        isinstance(event.get("paths", []), list) and isinstance(event.get("leases", []), list),
        "Supply lists of paths and exclusive resource IDs",
    )
    roots = [relative(path) for path in event.get("paths", [])]
    leases = set(event.get("leases", []))
    require(all(isinstance(x, str) and x for x in leases), "Invalid resource ID")
    if event["phase"] != "implement":
        require(not roots, "Only implementation tasks own product paths")
    for other in tasks.values():
        if other.get("status") == "released":
            continue
        if other["status"] == "running":
            phases = {event["phase"], other["phase"]}
            require("publish" not in phases, "Publication requires exclusive access")
            if phases <= {"implement", "verify"}:
                require(len(phases) == 1 and event["cycle"] == other["cycle"], "Conflicting candidate work")
            elif "implement" in phases and event.get("vm") == other.get("vm"):
                left, right = (PurePosixPath(t.get("repo", "")) for t in (event, other))
                require(
                    all(p.root == "/" and ".." not in p.parts for p in (left, right))
                    and checkout_key(event) != checkout_key(other)
                    and left != right and left not in right.parents and right not in left.parents,
                    "Use separate checkouts for concurrent investigation and implementation",
                )
        require(not leases.intersection(other.get("leases", [])), "Resource in use")
        if event.get("vm") != other.get("vm"):
            continue
        for field in ("terminal", "agent", "directory"):
            if field in event:
                require(event[field] != other.get(field), f"Worker {field} still in use")
        for name in other.get("paths", []):
            path = relative(name)
            require(
                all(r != path and r not in path.parents and path not in r.parents for r in roots),
                "Overlapping write scopes",
            )


class Evidence:
    """Bind checks to the candidate version used at dispatch."""

    def __init__(self):
        self.plans = {}
        self.results = {}
        self.frozen = {}
        self.pending = {}

    def checklist(self, state, event):
        cycle = event["cycle"]
        require(cycle not in state.verified, "Candidate already accepted")
        require("diagnosis" not in event, "Reference the candidate's diagnosis instead of copying it")
        item = state.items[event["item"]]
        require(
            item["revision"] == event["parent"] == state.tip and item["status"] == "candidate",
            "Register cases for a current candidate",
        )
        cases = event["cases"]
        require(isinstance(cases, dict) and cases, "Supply case IDs and verifier task keys")
        for case, task in cases.items():
            label(case)
            label(task)
        version = state.versions[event["item"]]
        previous = self.plans.get(cycle)
        if previous and previous["version"] != version:
            require(
                previous["item"] == event["item"]
                and not any(
                    task["kind"] == "task" and task["cycle"] == cycle and task["phase"] in ("implement", "verify")
                    for task in state.events.values()
                ),
                "Use a fresh cycle after dispatch",
            )
        if not previous or previous["version"] != version:
            timing = "diagnosis" in item
            require(event.get("timing_sensitive", timing) is timing, "Timing flag conflicts with diagnosis")
            if timing:
                require(
                    event.get("confirmed_diagnosis") == version,
                    "Confirm the current candidate's timing diagnosis before editing",
                )
            else:
                require("confirmed_diagnosis" not in event, "No diagnosis to confirm")
            self.plans[cycle] = dict(parent=state.tip, item=event["item"], cases={}, version=version)
        else:
            require(
                not {"timing_sensitive", "confirmed_diagnosis"} & event.keys(),
                "Extra cases cannot change the timing decision",
            )
        plan = self.plans[cycle]
        require(plan["version"] == version, "Replaced item needs a fresh checklist")
        require(
            plan["parent"] == state.tip
            and plan["item"] == event["item"]
            and not plan["cases"].keys() & cases.keys(),
            "Cannot replace an assigned case",
        )
        checks = event.get("checks", {})
        require(
            isinstance(checks, dict) and checks.keys() <= cases.keys(),
            "Checks must name newly assigned cases",
        )
        for case in checks:
            text_field(checks, case)
        plan.setdefault("checks", {}).update(checks)
        requirements = event.get("requirements", {})
        require(
            isinstance(requirements, dict) and requirements.keys() <= cases.keys(),
            "Requirements must name newly assigned cases",
        )
        for rule in requirements.values():
            platform_key(rule)
            text_field(rule, "fixture")
            artifacts = rule["artifacts"]
            require(
                isinstance(artifacts, list) and artifacts and len(set(artifacts)) == len(artifacts),
                "List named evidence artifacts",
            )
            for name in artifacts:
                label(name)
        plan.setdefault("requirements", {}).update(requirements)
        plan["cases"].update(cases)

    def writer_diagnosis(self, state, assignment):
        require(
            not {"timing_sensitive", "diagnosis", "confirmed_diagnosis"} & assignment.keys(),
            "The checklist owns the timing decision",
        )
        plan = self.plans.get(assignment["cycle"])
        require(
            plan
            and plan["item"] == assignment.get("item")
            and plan["parent"] == state.tip
            and plan["version"] == state.versions[plan["item"]],
            "A writer needs the current candidate's checklist",
        )
        return state.events[plan["version"]].get("diagnosis")

    def freeze(self, state, event):
        cycle = event["cycle"]
        plan = self.plans[cycle]
        writer = state.events[event["implementer"]]
        require(
            cycle not in self.frozen
            and writer["kind"] == "task"
            and writer["phase"] == "implement"
            and writer["cycle"] == cycle
            and plan["item"] == event["item"]
            and plan["version"] == state.versions[event["item"]]
            and plan["parent"] == state.tip == event["parent"],
            "Unexpected writer, parent or item",
        )
        require(
            not any(t["phase"] == "implement" and t["status"] == "running" for t in state.tasks.values()),
            "Confirm writer exit before freezing",
        )
        oid(event["index"])
        oid(event["tree"])
        text_field(event, "evidence")
        paths = event["paths"]
        require(
            isinstance(paths, list)
            and paths
            and len(set(paths)) == len(paths)
            and all(relative(path) for path in paths)
            and event.get("modes", {}).keys() <= set(paths)
            and re.fullmatch("[a-f0-9]{64}", event["digest"]),
            "Missing reviewed paths or diff digest",
        )
        self.frozen[cycle] = event

    def check_build(self, state, event):
        cycle = event["cycle"]
        manifest = event["build_manifest"]
        validate_manifest(manifest)
        require(
            all(manifest[k] == event[k] for k in ("tree", "parent", "build")),
            "Build manifest does not match the observed candidate",
        )
        if "reused_from" not in event:
            return
        previous = text_field(event, "reused_from")
        result = state.events[previous]
        require(
            result["kind"] == "result" and result["verdict"] == "pass" and "reused_from" not in result,
            "Reference an original passing build observation",
        )
        old = result["cycle"]
        producer = state.events[result["task"]]["agent"].strip()
        require(
            old != cycle and self.plans[old]["item"] == self.plans[cycle]["item"]
            and self.results[old, result["case"]] == previous
            and result["evidence"] != event["evidence"]
            and producer != state.events[event["task"]]["agent"].strip()
            and not any(
                task["agent"].strip() == producer for task in state.events.values()
                if task["kind"] == "task" and task["cycle"] == old and task["phase"] == "implement"
            ),
            "Use a current build observation and a fresh verifier with new evidence",
        )
        text_field(event, "impact")
        changes = build_delta(result["build_manifest"], manifest)
        checks = event["recheck"]
        require(
            isinstance(checks, dict) and sorted(checks) == changes
            and all(case in self.plans[cycle]["cases"] for case in checks.values()),
            "Assign every changed input to a case on the new checklist",
        )

    def observe(self, state, key, event):
        cycle = event["cycle"]
        if event["kind"] == "result":
            task = state.events[event["task"]]
            plan = self.plans[cycle]
            require(
                task["kind"] == "task"
                and task["phase"] == "verify"
                and task["cycle"] == cycle
                and plan["cases"][event["case"]] == event["task"]
                and event["parent"] == plan["parent"],
                "Wrong verifier, case or parent",
            )
            require(
                self.frozen[cycle]["tree"] == oid(event["tree"]),
                "Changes to a tested tree require a new cycle",
            )
            if "build_manifest" in event or "reused_from" in event:
                self.check_build(state, event)
            build = text_field(event, "build")
            require(
                plan.setdefault("builds", {}).setdefault(event["case"], build) == build,
                "A build changed within this case",
            )
            if "platform" in event:
                platform_key(event)
            obligation = plan["requirements"].get(event["case"])
            if obligation and event["verdict"] == "pass":
                require(
                    all(event[k] == obligation[k] for k in ("platform", "fixture")),
                    "Wrong platform or fixture for this case",
                )
                for artifact in obligation["artifacts"]:
                    text_field(event["artifacts"], artifact)
            self.results[cycle, event["case"]] = key
        require(event["verdict"] in ("pass", "fail", "inconclusive"), "Unknown observation")
        text_field(event, "evidence")
        if event["verdict"] != "pass":
            self.pending[key] = cycle

    def resolve(self, state, event):
        cycle = event["cycle"]
        before, after = event["previous"], event["replacement"]
        old, new = state.events[before], state.events[after]
        require(
            self.pending.get(before) == cycle
            and list(state.events).index(before) < list(state.events).index(after),
            "Reference an unresolved observation and later evidence",
        )
        item = old.get("item") or self.plans.get(cycle, {}).get("item")
        if new["kind"] == "opportunity":
            require(
                item
                and new["item"] == item
                and state.items[item] == new
                and new["status"] == "no_change"
                and new.get("resolution") == "disproved",
                "Link the explicit disproof of this finding",
            )
            state.disproof(new)
        elif new["kind"] == "verification":
            require(
                item and state.current_proofs.get(item) == after and new["cycle"] in state.prs,
                "Use the published repair of this item",
            )
        else:
            require(
                new["kind"] == "result"
                and new["cycle"] == cycle
                and new["verdict"] == "pass"
                and self.plans[cycle]["item"] == item,
                "Reference a subsequent passing result from this cycle",
            )
            for field in ("case", "tree", "parent", "task"):
                require(field not in old or old[field] == new[field], "Unrelated result")
            require(self.results[cycle, new["case"]] == after, "Stale resolution")
        text_field(event, "evidence")
        del self.pending[before]

    def validate(self, state, proof):
        cycle = proof["cycle"]
        plan = self.plans[cycle]
        frozen = self.frozen[cycle]
        require(
            proof["candidate"] == frozen["tree"]
            and proof["implementer"] == frozen["implementer"]
            and plan["version"] == state.versions[plan["item"]],
            "Proof differs from writer freeze",
        )
        require(
            proof["item"] == plan["item"] and proof["parent"] == plan["parent"], "Wrong validation checklist"
        )
        assigned = set(plan["cases"].values())
        workers = {
            k: task["agent"].strip()
            for k, task in state.events.items()
            if task["kind"] == "task" and task["cycle"] == cycle and task["phase"] == "verify"
        }
        writers = {
            task["agent"].strip()
            for task in state.events.values()
            if task["kind"] == "task" and task["cycle"] == cycle and task["phase"] == "implement"
        }
        require(
            assigned == workers.keys() and proof["verifier"] in assigned,
            "Account for every assigned verifier and every verifier task",
        )
        require(
            not writers.intersection(workers.values()) and len(set(workers.values())) == len(workers),
            "Use distinct independent verifier identities",
        )
        require(cycle not in self.pending.values(), "Unresolved negative evidence")
        for case in plan["cases"]:
            ref = self.results.get((cycle, case))
            require(
                ref
                and state.events[ref]["verdict"] == "pass"
                and state.events[ref]["tree"] == proof["verified"],
                f"Missing passing independent tree observation for {case}",
            )
            if "reused_from" in state.events[ref]:
                self.check_build(state, state.events[ref])


def authorization(run, grants, key, event):
    require(
        event["run_id"] == run["run_id"]
        and event["repo_id"] == run["repo_id"]
        and event["destination"] == run["host"] + "/" + run["repo"],
        "Wrong authorization scope",
    )
    require(event["location"] in ("vm", "leader"), "Unknown publication host")
    text_field(event, "actor")
    text_field(event, "evidence")
    actions = event["actions"]
    require(
        isinstance(actions, list)
        and set(actions) <= {"commit", "fetch", "push", "create", "edit", "attach", "resume"},
        "Unknown operation",
    )
    if event["location"] == "vm":
        require(set(actions) <= {"commit"}, "VM grants are limited to local commits")
    if "commit" in actions:
        require(event["location"] == "vm", "Only authorize commits on the VM")
        text_field(event, "committer")
    if "source" in event or "fetch" in actions:
        ssh_source(event["source"])
    hosts = event.get("redirect_hosts", [])
    require(
        isinstance(hosts, list) and all(re.fullmatch(r"[a-zA-Z0-9.-]+", h) for h in hosts),
        "Use explicit redirect host names",
    )
    if "supersedes" in event:
        require(event["supersedes"] in grants, "Unknown or stale authorization")
        del grants[event["supersedes"]]
    require(
        not any(
            g["location"] == event["location"] and set(g["actions"]).intersection(actions)
            for g in grants.values()
        ),
        "Supersede overlapping authorization explicitly",
    )
    grants[key] = event
