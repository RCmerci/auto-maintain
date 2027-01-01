"""Validate journal transitions and derive the local maintenance state."""

import re
from collections import defaultdict

from constraints import instant, label, oid, require, text_field
from decisions import Evidence, authorization, claim


def context(data):
    label(data["run_id"])
    require(re.fullmatch(r"[a-zA-Z0-9.-]+", data["host"]), "Invalid GitHub host")
    require(re.fullmatch(r"[\w.-]+/[\w.-]+", data["repo"]), "Invalid repo")
    require(
        type(data["repo_id"]) is int and data["repo_id"] > 0 and data["branch"] and data["authorization"],
        "Missing repository identity, branch or authorization record",
    )
    for key in ["base", "skills_sha"]:
        oid(data[key])
    return {"context": data, "events": {}, "timestamps": {}, "policy_version": 1}


MODES = (
    "architecture",
    "bugfix",
    "dependencies",
    "docs",
    "dx",
    "performance",
    "reliability",
    "simplify",
    "state-machine",
    "testing",
)
PRIORITIES = ("regression", "critical", "explore", "normal", "marginal")


def validate_note(note):
    require(isinstance(note["lines"], list) and note["lines"], "Missing note lines")
    for line in [note["title"], *note["lines"]]:
        require(
            isinstance(line, str) and line.strip() and len(line.splitlines()) == 1 and line == line.strip(),
            "Use a single nonempty line for the title and each note entry",
        )


def elapsed(intervals):
    total = 0
    last_end = None
    for start, end in sorted(intervals):
        if last_end is None or end > last_end:
            total += (end - max(start, last_end or start)).total_seconds()
            last_end = end
    return total


class Discovery:
    def __init__(self, run):
        self.start = instant(run["started_at"])
        self.deadline = instant(run["deadline"])
        require(self.start < self.deadline, "Deadline must follow the start")
        self.starts = {}
        self.ends = {}

    def record(self, key, event):
        at = instant(event["at"])
        if event["kind"] == "discovery_start":
            require(self.start <= at < self.deadline, "Discovery outside the run window")
            require(event["mode"] in MODES, "Unknown discovery mode")
            self.starts[key] = (event["cycle"], event["mode"], at)
        else:
            ref = event["start"]
            cycle, _, start = self.starts[ref]
            require(cycle == event["cycle"] and ref not in self.ends and start <= at, "Invalid discovery end")
            self.ends[ref] = at

    def budget(self, now):
        intervals = defaultdict(list)
        for key, (_, mode, start) in self.starts.items():
            end = min(self.ends.get(key, now), self.deadline)
            intervals[mode].append((start, max(start, end)))
        used = elapsed(pair for group in intervals.values() for pair in group)
        return dict(
            used_seconds=used,
            active=sorted(self.starts.keys() - self.ends.keys()),
            last_end=max(self.ends.values()).isoformat() if self.ends else None,
            mode_seconds={mode: elapsed(group) for mode, group in intervals.items()},
        )


class RunState:
    """Rebuild the same local decisions for append, planning and live inspection."""

    def __init__(self, journal):
        self.run = context(journal["context"])["context"]
        self.discovery = Discovery(self.run)
        self.change_policy = journal.get("policy_version", 0)
        self.failed_cycles = defaultdict(set)
        self.rejected = set()
        self.recent_fixes = []
        self.tip = self.baseline = self.run["base"]
        self.prs = {}
        self.repairs = {}
        self.retired = set()
        self.media = {}
        self.active = []
        self.events = {}
        self.items = {}
        self.versions = {}
        self.pending_steers = {}
        self.decisions = {}
        self.review_holds = {}
        self.hold_proofs = {}
        self.regressions = set()
        self.verified = {}
        self.current_proofs = {}
        self.evidence = Evidence()
        self.tasks = {}
        self.grants = {}
        self.direct = {}
        self.timing = journal["timestamps"]
        require(list(self.timing) == list(journal["events"]), "Missing event timestamp")
        times = [instant(stamp) for stamp in self.timing.values()]
        require(times == sorted(times), "Non-monotonic journal clock")
        self.stack_key = None
        self.upstream = None
        self.pending_writes = {}
        self.publication = {}

        self.modes = dict.fromkeys(MODES, "unexplored")
        self.areas = {}
        for key, event in journal["events"].items():
            self.apply(key, event)

    def apply(self, key, event):
        label(key)
        if key in self.events:
            require(self.events[key] == event, "Conflicting event. Inspect the saved record.")
            return False
        cycle = event["cycle"]
        require(re.fullmatch(r"[0-9]+", cycle), "Invalid cycle number")
        kind = event["kind"]
        if kind == "pr":
            self.publish(event)
            candidate = self.events[self.evidence.plans[cycle]["version"]]
            self.failed_cycles.pop(candidate["item"], None)
            if candidate.get("change_kind") == "bugfix":
                self.recent_fixes = [*self.recent_fixes[-1:], (candidate["area"], cycle)]
            else:
                self.recent_fixes.clear()
            if event.get("comparison_urls"):
                self.media[cycle] = key
        elif kind == "repair":
            proof = self.gate(cycle)
            token = text_field(event, "token")
            require(
                self.active and cycle not in self.repairs and cycle not in self.publication
                and self.review_holds.get(token) == proof["item"],
                "Bind a fresh verified repair to the blocking review before committing",
            )
            previous = self.active[-1]
            tip = self.prs[previous]
            require(
                event["number"] == tip["number"] == self.direct.get(token)
                and proof["parent"] == tip["head"],
                "Only the reviewed stack tip can be repaired in place",
            )
            require(
                previous not in self.media and not proof.get("comparisons"),
                "Use a stacked repair for comparison media",
            )
            self.repairs[cycle] = dict(
                token=token, previous=previous, number=tip["number"],
                branch=self.branch(previous), base_parent=tip.get("base_parent", tip["parent"]),
            )
        elif kind == "media_update":
            previous = self.media.get(cycle)
            require(
                previous and previous == event["previous"] and self.prs[cycle]["number"] == event["number"],
                "Update the latest media for the same published PR",
            )
            edit = self.publication[cycle].get("edit")
            require(
                edit
                and edit["number"] == event["number"]
                and edit["head"] == self.prs[cycle]["head"]
                and event["comparison_urls"] == edit.get("comparison_urls"),
                "Record the exact PR edit readback before replacing comparison link",
            )
            text_field(event, "reason")
            text_field(event, "evidence")
            require(
                event["comparison_urls"] != self.events[previous]["comparison_urls"],
                "No media changed",
            )
            self.media[cycle] = key
        elif kind in ("resume", "refresh"):
            oid(event["base"])
            text_field(event, "evidence")
            if kind == "resume":
                grant = self.grants[text_field(event, "authorization")]
                require(
                    "resume" in grant["actions"] and not self.pending_writes,
                    "Resume requires an active grant and reconciled writes",
                )
                require(
                    self.active and self.prs[self.active[-1]]["number"] == event["number"],
                    "Resume must follow the recorded stack tip",
                )
                self.active.clear()
            else:
                require(not self.active, "Only refresh an unstacked baseline")
            self.tip = self.baseline = event["base"]
            self.upstream = None
        elif kind == "note":
            validate_note(event)
        elif kind == "triage":
            self.triage(event)
        elif kind == "upstream":
            require(
                event["base"] == self.baseline
                and event["tip"] == self.tip
                and oid(event["upstream"]) != self.baseline,
                "Review the current tip against the moved target",
            )
            decision = event["decision"]
            require(decision in ("unrelated", "continue", "hold"), "Supply an explicit upstream decision")
            text_field(event, "evidence")
            if decision == "unrelated":
                require(event.get("conflict", False) is False, "A conflict requires reconciliation")
            if decision == "continue":
                require(
                    event["conflict"] is False and oid(event["merged_tree"]),
                    "Resolve conflicts before continuing",
                )
            self.upstream = event
        elif kind == "stack":
            require(
                [x["number"] for x in event["report"]["prs"]] == [pr["number"] for pr in self.stack_prs.values()],
                "Snapshot does not describe the recorded stack",
            )
            self.stack_key = key
        elif kind == "candidate_rejected":
            frozen = self.evidence.frozen[cycle]
            require(cycle not in self.verified and cycle not in self.rejected and frozen["tree"] == event["tree"],
                    "Reject only an unaccepted frozen candidate")
            text_field(event, "evidence")
            self.rejected.add(cycle)
            self.failed_cycles[self.evidence.plans[cycle]["item"]].add(cycle)
        elif kind == "freeze":
            self.evidence.freeze(self, event)
        elif kind == "checklist":
            self.evidence.checklist(self, event)
        elif kind == "result" or kind in ("evidence", "finding") and "verdict" in event:
            self.evidence.observe(self, key, event)
            if event["verdict"] != "pass":
                item = self.evidence.plans[cycle]["item"] if kind == "result" else event.get("item")
                if kind == "result" and event["verdict"] == "fail":
                    self.failed_cycles[item].add(cycle)
                if item in self.current_proofs:
                    self.invalidate(item, event)
        elif kind == "resolution":
            self.evidence.resolve(self, event)
        elif kind == "intent":
            text_field(event, "action")
            self.pending_writes[key] = event
        elif kind == "receipt":
            self.receipt(event)
        elif kind == "authorization":
            authorization(self.run, self.grants, key, event)
        elif kind == "task":
            if event["phase"] == "implement":
                self.evidence.writer_diagnosis(self, event)
                require(cycle not in self.evidence.frozen, "Use a new cycle after freeze")
            if event["phase"] in ("implement", "verify"):
                text_field(event, "agent")
                require(cycle not in self.verified, "Use a fresh cycle after acceptance")
            if "vm" in event:
                for field in ("vm", "terminal", "agent"):
                    text_field(event, field)
                claim(self.tasks, event)
                self.tasks[key] = dict(event, status="running")
        elif kind == "observation":
            task = self.tasks[event["task"]]
            require(task["cycle"] == cycle and task["status"] == "running", "Unexpected worker observation")
            task["observation"] = dict(event, key=key)
        elif kind == "resource" and "task" in event:
            task = self.tasks[event["task"]]
            next_status = {"running": "exited", "exited": "released"}
            require(
                cycle == task["cycle"] and event["status"] == next_status.get(task["status"]),
                "Unexpected worker transition",
            )
            task["status"] = event["status"]
            task[event["status"] + "_key"] = key
        elif kind == "verification":
            self.verify(key, event)
        elif kind == "opportunity":
            self.opportunity(event)
            if event["status"] != "improved":
                self.versions[event["item"]] = key
        elif kind == "steer":
            self.pending_steers[key] = dict(key=key, cycle=cycle, prompt=text_field(event, "prompt"))
        elif kind == "phase" and "steer" in event:
            self.resolve_steer(event)
        elif kind in ("discovery_start", "discovery_end"):
            self.discovery.record(key, event)
        else:
            require(kind in ("resource", "evidence", "phase", "finding"), "Unknown run event")
        self.events[key] = event
        return True

    def receipt(self, event):
        ref, cycle = event["intent"], event["cycle"]
        pending = self.pending_writes.get(ref)
        require(pending and pending["cycle"] == cycle, "Missing outstanding action")
        text_field(event, "evidence")
        if "fingerprint" in pending:
            require(event["fingerprint"] == pending["fingerprint"], "Wrong receipt")
            if "action" in event:
                action = event["action"]
                require(action == pending["action"], "Wrong receipt action")
                proof = self.events[self.verified[cycle]]
                require(oid(event["head"]) == pending.get("head", event["head"]), "Unexpected commit")
                if action == "commit" and "identity" in pending:
                    identity = pending["identity"]
                    require(event.get("identity") == identity
                            and event["author"] == event["committer"] == identity["login"],
                            "Commit receipt differs from the permitted leader identity")
                repair_push = action == "push" and cycle in self.repairs
                if action in ("commit", "create", "edit") or repair_push:
                    require(
                        (event["tree"], event["parent"]) == (proof["verified"], proof["parent"]),
                        "Unexpected tree or parent",
                    )
                if action in ("create", "edit") or repair_push:
                    require(
                        event["base"] == pending["base"]
                        and event["url"]
                        == f"https://{self.run['host']}/{self.run['repo']}/pull/{event['number']}",
                        "Unexpected PR readback",
                    )
                    if action == "edit" or repair_push:
                        require(pending["number"] == event["number"], "Edited a different PR")
                self.publication.setdefault(cycle, {})[action] = event
        del self.pending_writes[ref]

    def invalidate(self, item, event):
        previous = self.current_proofs.pop(item, None)
        if previous and self.events[previous]["cycle"] in self.prs:
            self.regressions.add(item)
        if item in self.regressions:
            self.track(item, event)

    def track(self, item, event, linked=None):
        number = event.get("pr")
        if number is None:
            number = next(
                (
                    self.prs[c]["number"]
                    for c in reversed(self.active)
                    if self.events[self.verified[c]]["item"] == (linked or item)
                ),
                None,
            )
        if number is not None:
            require(number in [p["number"] for p in self.prs.values()], "Unknown affected PR")
            self.direct[item] = number

    def affected(self):
        active = set(self.holds)
        roots = {n for key, n in self.direct.items() if key in active}
        result, inherited = {}, set()
        for cycle in self.active:
            number = self.prs[cycle]["number"]
            if number in roots:
                inherited.add(number)
            if inherited:
                result[str(number)] = sorted(inherited)
        return result

    def allowed(self, item):
        allowed = self.regressions.union(self.review_holds.values())
        return not allowed or (None not in allowed and item in allowed)

    @property
    def reviewed_upstream(self):
        review = self.upstream
        if review and (
            review["decision"] == "unrelated"
            or review["decision"] == "continue" and review["tip"] == self.tip
        ):
            return review["upstream"]
        return None

    def check_publication_access(self, cycle):
        require(
            not self.pending_writes
            and all(
                t["status"] == "released"
                or t["status"] == "exited" and t["phase"] in ("baseline", "investigate", "verify")
                or t["cycle"] == cycle and t["phase"] == "publish"
                for t in self.tasks.values()
            ),
            "Reconcile writes, stop readers and release writers before publication",
        )

    def gate(self, cycle):
        self.check_publication_access(cycle)
        ref = self.verified.get(cycle)
        require(ref, "Record independent verification before publication")
        proof = self.events[ref]
        item = proof["item"]
        if cycle in self.repairs:
            repair = self.repairs[cycle]
            require(
                self.active and self.active[-1] == repair["previous"]
                and self.review_holds.get(repair["token"]) == item,
                "The original PR or review changed",
            )
        require(
            self.allowed(item)
            and self.current_proofs.get(item) == ref
            and proof["parent"] == self.tip
            and cycle not in self.prs,
            "Blocked, stale or superseded proof",
        )
        self.evidence.validate(self, proof)
        return proof

    @property
    def stack_prs(self):
        return {c: pr for c, pr in self.prs.items() if c not in self.retired}

    def branch(self, cycle):
        if cycle in self.repairs:
            return self.repairs[cycle]["branch"]
        return f"auto-maintain/{self.run['run_id']}/{cycle}"

    def resolve_steer(self, event):
        key = text_field(event, "steer")
        require(key in self.pending_steers, "Unknown or resolved steer")
        if event["phase"] == "selected":
            require(
                int(event["cycle"]) >= int(self.pending_steers[key]["cycle"]),
                "Selection predates the request",
            )
            item = self.items[event["item"]]
            require(
                item in self.eligible_items() and item["revision"] == self.tip,
                "Select an eligible opportunity at the current tip",
            )
        else:
            require(event["phase"] == "deferred", "Select or defer the steer")
            text_field(event, "reason")
        del self.pending_steers[key]

    def publish(self, event):
        for field in ("parent", "head", "tree"):
            oid(event[field])
        cycle, number = event["cycle"], event["number"]
        require(type(number) is int and number > 0, "Invalid PR number")
        proof = self.gate(cycle)
        receipts = self.publication.get(cycle, {})
        repair = self.repairs.get(cycle)
        if repair:
            base = self.prs[repair["previous"]]["base"]
            require(number == repair["number"] and "push" in receipts, "Missing confirmed repair push")
            readback = receipts["push"]
        else:
            require(all(p["number"] != number for p in self.prs.values()), "PR number already recorded")
            base = self.branch(self.active[-1]) if self.active else self.run["branch"]
            require("create" in receipts, "Record the confirmed PR creation receipt first")
            readback = dict(receipts["create"], **receipts.get("edit", {}))
        require(
            event["base"] == base and event["parent"] == self.tip and event["head"] != self.tip,
            "Unexpected PR base or parent",
        )
        require(
            all(
                readback.get(k) == event.get(k)
                for k in ("number", "base", "head", "parent", "tree", "comparison_urls")
            ),
            "PR fields or comparison link differ from the confirmed readback",
        )
        require(
            (event["parent"], event["tree"]) == (proof["parent"], proof["verified"]),
            "Publication differs from verification",
        )
        if self.items[proof["item"]]["status"] == "improved":
            self.regressions.discard(proof["item"])
        require("base_parent" not in event, "PR base parent comes from its first publication")
        self.prs[cycle] = dict(event, url=readback["url"])
        if repair:
            self.retired.add(self.active.pop())
            self.prs[cycle]["base_parent"] = repair["base_parent"]
        self.active.append(cycle)
        self.tip = event["head"]

    def verify(self, key, event):
        cycle = event["cycle"]
        item = self.items[event["item"]]
        require(
            item["status"] == "candidate" and item["revision"] == self.tip == event["parent"],
            "Verify a current candidate on its confirmed parent",
        )
        require(cycle not in self.rejected, "Rejected candidate needs a new cycle")
        require(cycle not in self.prs and cycle not in self.verified, "Cycle already accepted")
        oid(event["candidate"])
        require(
            event["verdict"] == "pass" and event["candidate"] == event["verified"],
            "Missing passing verification on the frozen tree",
        )
        text_field(event, "evidence")

        writer = self.events[event["implementer"]]
        require(
            writer["kind"] == "task" and writer["phase"] == "implement" and writer["cycle"] == cycle,
            "Wrong writer",
        )
        require(self.allowed(event["item"]), "Resolve blocking work before acceptance")
        self.evidence.validate(self, event)
        self.verified[cycle] = key
        self.current_proofs[event["item"]] = key

    def triage(self, event):
        token, decision = text_field(event, "token"), event["decision"]
        require(decision in ("blocking", "addressed", "deferred", "dismissed"), "Invalid triage decision")
        linked = self.review_holds.get(token)
        if decision == "blocking":
            item = event.get("item", linked)
            require(item is None or item in self.items, "Unknown repair item")
            require(linked is None or item == linked, "Cannot redirect a blocking review")
            self.review_holds[token] = item
            if token not in self.hold_proofs or linked is None:
                self.hold_proofs[token] = self.current_proofs.get(item)
            self.track(token, event, item)
        elif token in self.review_holds:
            if decision == "dismissed":
                self.disproof(event)
            else:
                require(decision == "addressed", "Deferral cannot release a blocking review")
                ref = event["verification"]
                require(
                    linked
                    and self.current_proofs.get(linked) == ref
                    and ref in self.events
                    and ref != self.hold_proofs[token]
                    and self.events[ref]["cycle"] in self.prs,
                    "Link the published repair verification",
                )
            del self.review_holds[token]
            del self.hold_proofs[token]
        self.decisions[token] = decision

    def disproof(self, event):
        text_field(event, "evidence")
        require(event["revision"] == self.tip, "Disprove the concern at the current tip")

    def mode_reviews(self):
        reviews = [
            dict(item=item, reason="failed_candidates", cycles=sorted(cycles, key=int))
            for item, cycles in self.failed_cycles.items() if len(cycles) >= 2
        ]
        if len(self.recent_fixes) == 2 and self.recent_fixes[0][0] == self.recent_fixes[1][0]:
            reviews.append(dict(area=self.recent_fixes[0][0], reason="adjacent_bugfixes",
                                cycles=[cycle for _, cycle in self.recent_fixes]))
        return reviews

    def classify(self, event):
        kind = event.get("change_kind")
        require(kind in ("bugfix", "contract-extension", "feature", "maintenance"),
                "Classify the change separately from the specialist mode")
        if kind == "feature":
            source = text_field(event, "request")
            if source == "initial":
                prompt = self.run["authorization"]
            else:
                steer = self.events.get(source, {})
                require(steer.get("kind") == "steer", "Reference an explicit user request")
                prompt = steer["prompt"]
            require(text_field(event, "requested_behavior") in prompt,
                    "Quote the requested feature from the referenced user instruction")

    def opportunity(self, event):
        item, mode, area = event["item"], event["mode"], text_field(event, "area")
        label(item)
        oid(event["revision"])
        text_field(event, "evidence")
        require(mode in MODES, "Invalid mode")
        priority, status = event.get("priority"), event["status"]
        if "diagnosis" in event:
            require(status == "candidate", "Attach the diagnosis to a candidate")
            diagnosis = event["diagnosis"]
            require(isinstance(diagnosis, dict), "Supply a diagnosis with supporting evidence")
            text_field(diagnosis, "cause")
            text_field(diagnosis, "evidence")
        require(priority is None or priority in PRIORITIES, "Invalid opportunity priority")
        require(
            status in ("planned", "candidate", "no_change", "improved", "blocked", "deferred"),
            "Invalid opportunity status",
        )
        if status == "candidate" and self.change_policy:
            self.classify(event)
        if priority == "regression":
            self.regressions.add(item)
            self.track(item, event)
        if status == "improved":
            cycle = event["cycle"]
            ref = event["verification"]
            require(
                self.verified[cycle] == ref == self.current_proofs.get(item),
                "Link this item's independent verification",
            )
            proof = self.events[ref]
            published = self.prs.get(cycle)
            expected = published["head"] if published else proof["parent"]
            require(expected == event["revision"] == self.tip, "Wrong improvement revision")
            require(self.allowed(item), "Blocked improvement")
            if published:
                self.regressions.discard(item)
        elif status == "no_change" and item in self.regressions:
            require(event.get("resolution") == "disproved", "Regression needs explicit disproof")
            self.disproof(event)
            self.regressions.remove(item)
        if status != "improved":
            self.current_proofs.pop(item, None)
        if "consolidated_into" in event:
            target = event["consolidated_into"]
            require(
                status == "deferred" and item not in self.regressions and target in self.items,
                "Only consolidate deferred work into a known item",
            )
            while target:
                require(target != item, "Cyclic consolidation")
                target = self.items[target].get("consolidated_into")
        self.items[item] = event
        area_modes = self.areas.setdefault(area, {})
        area_modes.setdefault(mode, "unexplored")
        for coverage in (area_modes, self.modes):
            if status == "improved":
                coverage[mode] = "improved"
            elif status in ("candidate", "no_change") and coverage[mode] == "unexplored":
                coverage[mode] = "investigated"

    @property
    def holds(self):
        return sorted(self.regressions | self.review_holds.keys())

    def eligible_items(self):
        for key, item in self.items.items():
            if not self.allowed(key):
                continue
            if item["status"] in ("planned", "candidate"):
                yield item

    def plan(self, now):
        queue = [dict(item, needs_recheck=item["revision"] != self.tip) for item in self.eligible_items()]
        gaps = [
            item
            for item in self.items.values()
            if item["status"] in ("blocked", "deferred") and "consolidated_into" not in item
        ]
        unpublished = [
            item for item, ref in self.current_proofs.items() if self.events[ref]["cycle"] not in self.prs
        ]
        return dict(
            tip=self.tip,
            modes=self.modes,
            areas=self.areas,
            holds=self.holds,
            affected_prs=self.affected(),
            current=self.items,
            current_proofs=self.current_proofs,
            unresolved=list(self.evidence.pending),
            pending_steers=list(self.pending_steers.values()),
            queue=queue,
            mode_reviews=self.mode_reviews(),
            gaps=gaps,
            unpublished=unpublished,
            clock=dict(
                started_at=self.discovery.start.isoformat(),
                deadline=self.discovery.deadline.isoformat(),
                elapsed_seconds=max(0, (now - self.discovery.start).total_seconds()),
                remaining_seconds=max(0, (self.discovery.deadline - now).total_seconds()),
            ),
            budget=self.discovery.budget(now),
        )
