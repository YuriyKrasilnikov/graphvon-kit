"""Local decisions and counterexamples for the version-1 method."""

from contextlib import chdir, redirect_stdout
from dataclasses import asdict, replace
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from graphvon.method import (
    DEFAULT_PATH, Assessment, Evidence, Facts, MethodError, Unavailable,
    load_method, parse_method, resolve,
)


BASE = Path(__file__).resolve().parents[1] / "docs" / "method" / "base.toml"

# The project defines its public promises separately from the selected checks.
REPORTS = """
version = 1

[sources]
archive = { revision = "7", owner = "Records steward" }
product = { revision = "3", owner = "Product lead" }
local = { revision = "2", owner = "Editor team" }

[requirements.new]
source = "product"
condition = "Preserve captions in newly saved reports."
scopes = ["*"]
operations = ["write"]
applies = "required"
reason = "Authors reopen their own reports."
acceptor = "Product lead"
revisit = "Writer changes."

[requirements.old]
source = "archive"
condition = "Preserve the subtitle as the caption on an earlier report."
scopes = ["reports"]
operations = ["read-archive"]
applies = "required"
reason = "Readers keep reports across updates."
acceptor = "Records steward"
revisit = "Supported versions change."

[requirements.store]
source = "product"
condition = "Apply format changes through the store."
scopes = ["reports"]
operations = ["migrate"]
applies = "required"
reason = "All readers must see one interpretation."
acceptor = "Product lead"
revisit = "Another service gains write access."
requires = ["new"]
shared = ["old"]
state_owner = "Report store"

[requirements.promise]
source = "product"
condition = "Tell readers which formats open."
scopes = ["reports"]
operations = ["advise"]
applies = "required"
reason = "Readers need to decide whether to convert."
acceptor = "Product lead"
revisit = "Reader behavior changes."
shared = ["old"]

[requirements.ship]
source = "product"
condition = "The instructions work on the delivered store."
scopes = ["reports"]
operations = ["release"]
applies = "required"
reason = "A working prototype can differ from the release."
acceptor = "Product lead"
revisit = "The selected build changes."
requires = ["store", "promise"]

[practices.roundtrip]
requirement = "new"
source = "local"
decision = "selected"
view = "Writer test"
consumer = "Editor"
owner = "Writer team"
mechanism = "writer"
version = "1"
mode = "test"
check = "Save a caption and reopen."

[practices.importer]
requirement = "store"
source = "local"
decision = "selected"
view = "Migration test"
consumer = "Store team"
owner = "Importer team"
mechanism = "trace"
version = "1"
mode = "test"
check = "Trace updates from both formats through the store."
state_owner = "Report store"
preserves = ["old"]

[practices.manual]
requirement = "promise"
source = "local"
decision = "selected"
view = "Handbook"
consumer = "Report reader"
owner = "Documentation editor"
mechanism = "walkthrough"
version = "1"
mode = "manual"
check = "Use the guide to open a previous report."
preserves = ["old"]

[practices.smoke]
requirement = "ship"
source = "local"
decision = "selected"
view = "Release record"
consumer = "Release maintainer"
owner = "Release team"
mechanism = "walkthrough"
version = "1"
mode = "manual"
check = "Repeat the documented procedure on the actual build."
"""

LEGACY = """
[practices.retention]
requirement = "old"
source = "local"
decision = "selected"
view = "Conversion result"
consumer = "Records steward"
owner = "Archive team"
mechanism = "fixture"
version = "1"
mode = "test"
check = "Open a report saved by the previous writer and compare its subtitle with the displayed caption."
"""

ALTERNATIVE = LEGACY.replace("retention", "replay").replace("selected", "alternative").replace(
    'mechanism = "fixture"', 'mechanism = "replay"')
PROFILE = REPORTS + LEGACY + ALTERNATIVE


def codes(result):
    return {hold.code for hold in result.holds}


def observed(method):
    """Simulate an assessed baseline for comparing a changed input."""
    facts = Facts({"archive": "7", "product": "3", "local": "2"},
                  {"writer": "1", "trace": "1", "walkthrough": "1", "fixture": "1"},
                  {key: "sample A" for key in method.requirements}, {})
    checks = resolve(method, "reports", facts).results
    return replace(facts, evidence={
        key: Evidence(result.basis, "pass", "Reviewer", "Expected result on sample A", "Fixture only")
        for key, result in checks.items()
    })


class StarterTests(unittest.TestCase):
    def test_saved_report_walkthrough_reaches_a_new_decision_after_repair(self):
        guide = BASE.with_name("README.md")
        example = guide.read_text(encoding="utf-8").split("```python\n", 1)[1].split("\n```", 1)[0]
        demo = {}
        with chdir(BASE.parents[2]), redirect_stdout(StringIO()):
            exec(compile(example, str(guide), "exec"), demo)
        self.assertEqual(demo["review"].available, ("plan",))
        blocked, accepted = demo["blocked"], demo["accepted"]
        self.assertEqual(codes(blocked.results["evidence"]), {"fail"})
        self.assertIn("evidence", {hold.reference for hold in blocked.results["delivery"].holds})
        self.assertIn("accept", blocked.held)
        self.assertIn("format", blocked.available)
        self.assertIn("accept", accepted.available)
        self.assertNotEqual(accepted.results["evidence"].basis, blocked.results["evidence"].basis)
        self.assertEqual(accepted.results["layout"], blocked.results["layout"])

    def test_before_first_commit_without_remote_or_assignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {"PATH": os.environ["PATH"], "HOME": tmp, "GIT_CONFIG_NOSYSTEM": "1"}
            subprocess.run(["git", "init", "--quiet"], cwd=root, env=env, check=True)
            self.assertFalse((root / DEFAULT_PATH).exists())
            method = load_method(BASE)
            review = resolve(method, "preserve reports", Facts({"starter": "1"}, {}, {}, {}))
            self.assertEqual(set(review.held), {"plan", "split", "design", "document",
                                                "verify", "accept", "review-method"})
            self.assertFalse(review.available)
            self.assertTrue(all("proposed" in codes(row) for row in review.results.values()))
            self.assertEqual(review.results["delivery"].requirement.acceptor, "Project maintainer")
            self.assertEqual(set(root.iterdir()), {root / ".git"})

    def test_explicit_locations_and_different_project_terms(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path, name in [(DEFAULT_PATH, "retention"), (Path("standards/export.toml"), "backfile")]:
                with self.subTest(path=path):
                    file = root / path
                    file.parent.mkdir()
                    text = PROFILE.replace("retention", name)
                    file.write_text(text, encoding="utf-8")
                    method = load_method(file)
                    review = resolve(method, "reports", observed(method))
                    self.assertFalse(review.held)
                    self.assertEqual(review.results["old"].selected, name)
                    self.assertEqual(file.read_text(encoding="utf-8"), text)

    def test_bad_projection_never_selects_the_starter(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "declared.toml"
            with self.assertRaises(MethodError) as exc:
                load_method(file)
            self.assertEqual(exc.exception.kind, "missing")
            with self.assertRaises(MethodError) as exc:
                load_method(file.parent)
            self.assertEqual(exc.exception.kind, "inaccessible")
            file.write_bytes(b"\xff")
            with self.assertRaises(MethodError):
                load_method(file)
            file.write_text("version = 2", encoding="utf-8")
            with self.assertRaises(MethodError) as exc:
                load_method(file)
            self.assertEqual(exc.exception.kind, "unsupported")

    def test_invalid_references_types_and_cycles(self):
        for old, new in [
            ("version = 1", "version = true"), ("version = 1", "version = 1\nversion = 1"),
            ("revision =", "typo ="), ('"7"', '""'), ('"required"', '"maybe"'),
            ('source = "product"', 'source = "elsewhere"'), ('["*"]', '"*"'),
            ('["write"]', '[]'), ('["write"]', '["write", "write"]'),
            ('["new"]', '["missing"]'), ('["new"]', '["ship"]'),
            ('shared = ["old"]', 'shared = ["new"]'), ('"selected"', '"automatic"'),
            ('requirement = "new"', 'requirement = "missing"'),
            ('preserves = ["old"]', 'preserves = ["promise"]'),
        ]:
            with self.subTest(old=old, new=new), self.assertRaises(MethodError):
                parse_method(PROFILE.replace(old, new, 1))



class ResolutionTests(unittest.TestCase):
    def setUp(self):
        self.method = parse_method(PROFILE)
        self.facts = observed(self.method)

    def evaluate(self, text=PROFILE, **updates):
        return resolve(parse_method(text), "reports", replace(self.facts, **updates))

    def test_original_v1_evidence_keeps_unsorted_dependency_order(self):
        # Reconstruct the original record independently of today's resolver.
        rule = self.method.requirements["ship"]
        self.assertEqual(rule.requires, ("store", "promise"))
        record = {
            "version": 1, "scope": "reports", "subject": "sample A",
            "requirement": ["ship", asdict(rule), asdict(self.method.sources["product"])],
            "practice": ["smoke", asdict(self.method.practices["smoke"]),
                         asdict(self.method.sources["local"])],
            "dependencies": {key: self.facts.evidence[key].basis for key in rule.requires},
        }
        original = hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode())
        entry = Evidence(original.hexdigest(), "pass", "Maintainer", "Both formats opened.", "Sample A")
        result = self.evaluate(evidence={**self.facts.evidence, "ship": entry})
        self.assertIn("release", result.available)
        self.assertEqual(result.results["ship"].basis, entry.basis)
        compared = resolve(self.method, "reports", self.facts, expected=parse_method(PROFILE))
        self.assertIn("stale", codes(compared.results["new"]))
        self.assertIn("release", compared.held)

    def test_one_gap_and_two_competing_decisions(self):
        gap = self.evaluate(REPORTS)
        self.assertEqual(codes(gap.results["old"]), {"uncovered"})
        self.assertEqual(gap.results["old"].operations, ("advise", "migrate", "read-archive", "release"))
        self.assertEqual(gap.available, ("write",))
        self.assertEqual(codes(gap.results["store"]), {"shared"})
        self.assertEqual(codes(gap.results["ship"]), {"requires"})
        both = self.evaluate(PROFILE.replace('"alternative"', '"selected"'))
        self.assertEqual(codes(both.results["old"]), {"conflict"})
        self.assertEqual(both.results["old"].choices, ("retention", "replay"))
        self.assertEqual(both.available, ("write",))
        self.assertFalse(self.evaluate().held)

    def test_project_can_switch_to_an_observed_alternative(self):
        text = (REPORTS + LEGACY.replace('"selected"', '"alternative"')
                + ALTERNATIVE.replace('"alternative"', '"selected"'))
        unavailable = self.evaluate(text)
        self.assertIn("mechanism-unknown", codes(unavailable.results["old"]))
        mechanisms = {**self.facts.mechanisms, "replay": "1"}
        changed = self.evaluate(text, mechanisms=mechanisms)
        self.assertEqual(changed.results["old"].selected, "replay")
        self.assertIn("stale", codes(changed.results["old"]))
        self.assertEqual(changed.available, ("write",))
        applied = self.evaluate(text, mechanisms=mechanisms, evidence={
            key: replace(self.facts.evidence[key], basis=row.basis,
                         observation="Verified with the replay procedure on sample A.")
            for key, row in changed.results.items() if key != "new"
        } | {"new": self.facts.evidence["new"]})
        self.assertFalse(applied.held)

    def test_unavailable_source_is_local_and_attributable(self):
        for problem in Unavailable:
            with self.subTest(problem=problem):
                result = self.evaluate(sources={**self.facts.sources, "archive": problem})
                old = result.results["old"]
                self.assertEqual(old.holds[0].code, "source-" + problem.value)
                self.assertEqual(old.holds[0].owner, "Records steward")
                self.assertEqual(old.requirement.source, "archive")
                self.assertEqual(old.source.revision, "7")
                self.assertIsNone(old.basis)
                self.assertEqual(result.available, ("write",))
        missing = self.evaluate(sources={"local": "2", "product": "3"})
        self.assertIn("source-unknown", codes(missing.results["old"]))
        missing = self.evaluate(sources={"archive": "7", "product": "3"})
        self.assertEqual(missing.results["old"].holds[0].owner, "Editor team")

    def test_scope_and_exclusion_cannot_erase_a_dependency(self):
        other = resolve(self.method, "notes", self.facts)
        self.assertEqual(set(other.results), {"new"})
        self.assertEqual(codes(other.results["new"]), {"stale"})
        narrow = self.evaluate(PROFILE.replace('["reports"]', '["imports"]', 1))
        self.assertIn("scope", codes(narrow.results["old"]))
        self.assertIn("migrate", narrow.held)
        exclusion = PROFILE.replace('applies = "required"\nreason = "Readers keep reports across updates."',
                                    'applies = "excluded"\nreason = "This edition has no archives."')
        result = self.evaluate(exclusion)
        self.assertEqual(result.results["old"].status, "excluded")
        self.assertIn("shared", codes(result.results["store"]))
        unresolved = self.evaluate(exclusion.replace('"excluded"', '"unknown"'))
        self.assertIn("unknown", codes(unresolved.results["old"]))
        self.assertEqual(unresolved.available, ("write",))

    def test_architecture_accepts_an_equivalent_refactor_and_preserves_the_promise(self):
        refactor = PROFILE.replace("Trace updates", "Trace delegated updates")
        before = self.evaluate(refactor)
        self.assertEqual(before.held, ("migrate", "release"))
        self.assertEqual(before.results["promise"].status, "satisfied")
        reviewed = observed(parse_method(refactor))
        self.assertFalse(self.evaluate(refactor, evidence=reviewed.evidence).held)
        for old, new, code in [
            ('state_owner = "Report store"\npreserves', 'state_owner = "Editor"\npreserves', "state-owner"),
            ('preserves = ["old"]', "preserves = []", "omitted-shared"),
        ]:
            with self.subTest(code=code):
                result = self.evaluate(PROFILE.replace(old, new, 1))
                self.assertIn(code, codes(result.results["store"]))
                self.assertEqual(result.held, ("migrate", "release"))
                self.assertEqual(result.results["old"].status, "satisfied")

    def test_changed_revision_reopens_only_dependent_advice_and_checks(self):
        readings = {**self.facts.sources, "archive": "8"}
        changed = self.evaluate(sources=readings)
        self.assertIn("source-changed", codes(changed.results["old"]))
        self.assertEqual(changed.available, ("write",))
        self.assertIn("stale", codes(changed.results["old"]))
        self.assertIn("stale", codes(changed.results["ship"]))
        updated = self.evaluate(PROFILE.replace('revision = "7"', 'revision = "8"'), sources=readings)
        self.assertEqual(updated.available, ("write",))
        for key in ("old", "promise", "store", "ship"):
            self.assertIn("stale", codes(updated.results[key]))
            self.assertEqual(updated.results[key].evidence, self.facts.evidence[key])
        self.assertEqual(updated.results["new"].basis, self.facts.evidence["new"].basis)
        same_revision = self.evaluate(PROFILE.replace("as the caption", "as the full caption"))
        self.assertEqual(same_revision.held, updated.held)
        self.assertFalse(self.evaluate(PROFILE.replace('"replay"', '"another option"')).held)

    def test_changed_source_reaches_retained_evidence_across_missing_checks(self):
        independent = self.evaluate().results["new"]
        for missing in ({"old"}, {"old", "store", "promise"}):
            evidence = {k: v for k, v in self.facts.evidence.items() if k not in missing}
            for revision, old_code in (("7", "evidence"), ("8", "source-changed")):
                with self.subTest(missing=missing, revision=revision):
                    sources = {**self.facts.sources, "archive": revision}
                    result = self.evaluate(sources=sources, evidence=evidence)
                    self.assertEqual(result.available, ("write",))
                    self.assertEqual(result.held, ("advise", "migrate", "read-archive", "release"))
                    self.assertEqual(result.results["new"], independent)
                    self.assertEqual(codes(result.results["old"]), {old_code})
                    for key, link in (("store", "shared"), ("promise", "shared"), ("ship", "requires")):
                        row = result.results[key]
                        self.assertEqual(row.status, "held")
                        self.assertIn(link, codes(row))
                        self.assertEqual(row.evidence, evidence.get(key))
                        self.assertEqual("stale" in codes(row), revision == "8" and key in evidence, key)

    def test_subject_mechanism_and_missing_evidence(self):
        changed = self.evaluate(subjects={**self.facts.subjects, "promise": "sample B"})
        self.assertEqual(changed.held, ("advise", "release"))
        self.assertEqual(codes(changed.results["promise"]), {"stale"})
        gone = self.evaluate(mechanisms={**self.facts.mechanisms, "trace": Unavailable.MISSING})
        self.assertIn("mechanism-missing", codes(gone.results["store"]))
        self.assertEqual(gone.held, ("migrate", "release"))
        missing = self.evaluate(evidence={k: v for k, v in self.facts.evidence.items() if k != "old"})
        self.assertEqual(missing.available, ("write",))
        self.assertEqual(codes(missing.results["old"]), {"evidence"})
        self.assertIn("previous writer", missing.results["old"].holds[0].next_step)
        with self.assertRaises(MethodError):
            self.evaluate(evidence={"old": True})

    def test_new_round_trip_can_pass_while_an_older_report_loses_a_field(self):
        def reopen(saved):
            row = json.loads(saved)
            return {"title": row["title"], "caption": row.get("caption", "")}

        new = {"title": "Costs", "caption": "EUR"}
        previous = '{"title":"Costs","subtitle":"EUR"}'
        self.assertEqual(reopen(json.dumps(new)), new)
        self.assertEqual(reopen(previous)["caption"], "")
        checks = self.facts.evidence
        mislabeled = self.evaluate(evidence={**checks, "old": checks["new"]})
        self.assertIn("stale", codes(mislabeled.results["old"]))
        for outcome, observation in [
            ("insufficient", "Only a new report was reopened."),
            ("fail", "The earlier report lost its EUR caption."),
        ]:
            with self.subTest(outcome=outcome):
                old = replace(checks["old"], outcome=outcome, observation=observation)
                result = self.evaluate(evidence={**checks, "old": old})
                self.assertEqual(codes(result.results["old"]), {outcome})
                self.assertEqual(result.available, ("write",))
                self.assertIn("shared", codes(result.results["promise"]))
                self.assertEqual(result.results["new"].evidence, checks["new"])
        migrated = json.loads(previous)
        migrated["caption"] = migrated.pop("subtitle")
        self.assertEqual(reopen(json.dumps(migrated)), new)
        fixed = self.evaluate(subjects={**self.facts.subjects, "old": "sample B with conversion"})
        self.assertIn("stale", codes(fixed.results["old"]))
        retest = replace(checks["old"], basis=fixed.results["old"].basis,
                         observation="After conversion the earlier report displays EUR.")
        resumed = self.evaluate(subjects={**self.facts.subjects, "old": "sample B with conversion"},
                                evidence={**checks, "old": retest})
        self.assertEqual(resumed.results["old"].status, "satisfied")
        self.assertIn("release", resumed.held)

    def test_a_narrow_selection_cannot_override_a_broader_condition(self):
        shared_operation = PROFILE.replace('operations = ["read-archive"]', 'operations = ["write"]')
        method = parse_method(shared_operation)
        facts = observed(method)
        blocked = resolve(method, "reports", replace(facts, evidence={
            key: entry for key, entry in facts.evidence.items() if key != "new"
        }))
        self.assertEqual(blocked.results["old"].status, "satisfied")
        self.assertIn("write", blocked.held)
        self.assertNotIn("write", blocked.available)


# The printer's order is independent of the shop's choice of procedures.
ORDER = """
version = 1
[sources.order]
revision = "6"
owner = "Buyer"

[requirements.ink]
source = "order"
condition = "The proof matches the colour swatch."
scopes = ["press"]
operations = ["proof"]
applies = "required"
reason = "The cover must match the original."
acceptor = "Print lead"
revisit = "Stock changes."

[requirements.fold]
source = "order"
condition = "The folded proof opens flat."
scopes = ["press"]
operations = ["proof"]
applies = "required"
reason = "Readers use both pages."
acceptor = "Print lead"
revisit = "Binding changes."

[requirements.run]
source = "order"
condition = "The full run matches the proof."
scopes = ["press", "studio"]
operations = ["print", "reprint"]
applies = "required"
reason = "The edition must be uniform."
acceptor = "Print lead"
revisit = "Press changes."
shared = ["ink", "fold"]

[requirements.parcel]
source = "order"
condition = "Pack flat copies from the approved run."
scopes = ["press"]
operations = ["pack"]
applies = "required"
reason = "The parcel must fit the shelf."
acceptor = "Binder"
revisit = "Parcel size changes."
requires = ["run", "fold"]

[requirements.title]
source = "order"
condition = "Check the title spelling in the manuscript."
scopes = ["press"]
operations = ["typeset"]
applies = "required"
reason = "Readers search by title."
acceptor = "Editor"
revisit = "Title changes."
"""

INSERT = """
[requirements.insert]
source = "order"
condition = "Include a map."
scopes = ["press"]
operations = ["enclose"]
applies = "required"
reason = "The order includes a map."
acceptor = "Binder"
revisit = "Edition changes."
"""


def shop(rules, preserves='["ink", "fold"]'):
    """Give every surviving condition a selected check in the working copy."""
    for key in parse_method(rules).requirements:
        rules += f"""
[practices.check-{key}]
requirement = "{key}"
source = "order"
decision = "selected"
view = "Inspection sheet"
consumer = "Printer"
owner = "Shop"
mechanism = "inspection"
version = "2"
mode = "manual"
check = "Compare {key} with the order."
preserves = {preserves if key == "run" else "[]"}
"""
    return parse_method(rules)


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.expected = parse_method(ORDER + INSERT)
        self.method = shop(ORDER + INSERT)
        self.facts = Facts({"order": "6"}, {"inspection": "2"},
                           {key: "Edition 3 on linen" for key in self.expected.requirements}, {})
        self.assessments = {}

    def evaluate(self):
        return resolve(self.method, "press", self.facts, expected=self.expected,
                       assessments=self.assessments)

    def observe(self, key, observation="Matches the sample", outcome="pass"):
        row = self.evaluate().results[key]
        entry = Evidence(row.basis, "pass", "Printer", observation, "One edition")
        self.facts = replace(self.facts, evidence={**self.facts.evidence, key: entry})
        self.assessments[key] = Assessment(self.facts.subjects[key], entry, outcome, "Inspector",
                                           "Compare the sample with the buyer's order.")

    def passed(self):
        """Fresh simulated passes in prerequisite order, including the independent title."""
        for key in self.method.requirements:
            row = self.evaluate().results[key]
            if row.basis is not None:
                self.observe(key)
        return self.evaluate()

    def test_missing_rule_wrong_scope_and_lost_operation_survive_fresh_passes(self):
        self.facts = replace(self.facts, subjects={key: value for key, value in self.facts.subjects.items()
                                                   if key != "insert"})
        for replacement, code in [
            ("", "missing-requirement"),
            (INSERT.replace('["press"]', '["pres"]'), "scope"),
            (INSERT.replace('["enclose"]', '["wrap"]'), "missing-operation"),
            (INSERT.replace('"required"', '"excluded"'), "expectation"),
        ]:
            with self.subTest(code=code):
                self.method = shop(ORDER + replacement)
                result = self.passed()
                self.assertIn("enclose", result.held)
                self.assertNotIn("enclose", result.available)
                problem = result.results["insert"]
                self.assertIn(code, codes(problem))
                self.assertEqual(problem.holds[0].owner, "Buyer")
                self.assertTrue(problem.holds[0].next_step)
                self.assertTrue(all(result.results[k].status == "satisfied"
                                    for k in self.expected.requirements if k != "insert"))

        # The map also matters when another successful check still covers the operation.
        self.expected = parse_method(ORDER + INSERT.replace('["enclose"]', '["proof"]'))
        self.method = shop(ORDER)
        self.assertEqual(self.passed().held, ("proof",))

    def test_only_the_order_can_authorize_the_exclusion(self):
        revised = ORDER + INSERT.replace('"required"', '"excluded"').replace(
            "The order includes a map.", "This edition ships without a map.")
        self.method = shop(revised)
        self.assertEqual(self.passed().held, ("enclose",))
        self.expected = parse_method(revised)
        decision = self.evaluate()
        self.assertEqual(decision.results["insert"].status, "excluded")
        self.assertFalse(decision.held)
        self.facts = replace(self.facts, sources={"order": Unavailable.UNKNOWN})
        self.assertIn("enclose", self.evaluate().held)

    def test_lost_shared_edge_in_rule_and_practice_despite_complete_local_passes(self):
        original = self.expected
        narrower = (ORDER + INSERT).replace('["ink", "fold"]', '["ink"]')
        self.method = shop(narrower, '["ink"]')
        self.expected = parse_method(narrower)
        local = self.passed()
        self.assertFalse(local.held)
        self.assertEqual(set(self.assessments), set(original.requirements))
        self.expected = original
        result = self.evaluate()
        self.assertEqual(result.held, ("pack", "print", "reprint"))
        self.assertEqual(result.results["title"], local.results["title"])
        self.assertEqual(result.results["fold"].status, "satisfied")
        gap, = result.results["run"].holds
        self.assertEqual((gap.code, gap.reference, gap.owner), ("omitted-shared", "fold", "Buyer"))
        self.assertIn("requires", codes(result.results["parcel"]))
        self.assertEqual(result.results["parcel"].evidence, self.facts.evidence["parcel"])

    def test_prerequisites_cannot_be_dropped_or_resolved_by_exclusion(self):
        self.method = shop((ORDER + INSERT).replace('["run", "fold"]', '["run"]'))
        self.assertIn("omitted-requires", codes(self.passed().results["parcel"]))
        for applies in ("unknown", "conflict", "excluded"):
            with self.subTest(applies=applies):
                changed = (ORDER + INSERT).replace('"required"', f'"{applies}"', 1)
                self.expected = parse_method(changed)
                self.method = shop(changed)
                result = self.evaluate()
                self.assertIn("shared", codes(result.results["run"]))
                self.assertIn("pack", result.held)
                self.assertIn("typeset", result.available)

    def test_identical_text_pass_can_be_sufficient_only_for_the_text_claim(self):
        for key in ("ink", "title"):
            self.observe(key, "Read the manuscript", "pass" if key == "title" else "insufficient")
        result = self.evaluate()
        self.assertIn("typeset", result.available)
        self.assertEqual(codes(result.results["ink"]), {"insufficient"})
        entry = self.facts.evidence["ink"]
        self.assertEqual(entry.outcome, "pass")
        review = self.assessments.pop("ink")
        self.assertEqual(codes(self.evaluate().results["ink"]), {"assessment"})
        self.assessments["ink"] = replace(review, assessor=entry.assessor, outcome="pass")
        self.assertEqual(codes(self.evaluate().results["ink"]), {"assessment"})
        self.observe("ink", "Compared the printed sheet to the swatch")
        approved = self.assessments["ink"]
        self.assertEqual(self.evaluate().results["ink"].status, "satisfied")
        for wrong in (replace(approved, subject="Another edition"), replace(approved, evidence=entry)):
            self.assessments["ink"] = wrong
            self.assertEqual(codes(self.evaluate().results["ink"]), {"stale"})
        self.assessments["ink"] = "Inspector"
        with self.assertRaises(MethodError):
            self.evaluate()

    def test_reassessment_cannot_revive_old_downstream_passes(self):
        baseline = self.passed()
        self.assertFalse(baseline.held)
        old = self.assessments["ink"]
        self.assessments["ink"] = replace(old, outcome="insufficient")
        self.assertIn("pack", self.evaluate().held)
        self.assessments["ink"] = replace(old, reason="Confirmed under daylight.")
        self.assertIn("stale", codes(self.evaluate().results["run"]))
        self.observe("ink", "Compared the proof again under daylight")
        result = self.evaluate()
        self.assertEqual(result.results["title"], baseline.results["title"])
        self.assertEqual(result.results["run"].assessment, baseline.results["run"].assessment)
        self.assertIn("stale", codes(result.results["run"]))
        self.observe("run")
        self.assertEqual(self.evaluate().held, ("pack",))
        self.assertIn("stale", codes(self.evaluate().results["parcel"]))
        self.observe("parcel")
        self.assertFalse(self.evaluate().held)

    def test_reordering_is_harmless_but_a_changed_subject_or_expectation_matters(self):
        baseline = self.passed()
        reordered = (ORDER + INSERT).replace('["ink", "fold"]', '["fold", "ink"]').replace(
            '["press", "studio"]', '["studio", "press"]').replace(
            '["print", "reprint"]', '["reprint", "print"]').replace(
            '["run", "fold"]', '["fold", "run"]')
        self.method = shop(reordered, '["fold", "ink"]')
        self.expected = parse_method(reordered)
        self.assertFalse(self.evaluate().held)
        self.expected = parse_method(reordered.replace("Stock changes.", "Stock or lighting changes."))
        result = self.evaluate()
        self.assertIn("stale", codes(result.results["ink"]))
        self.assertEqual(result.results["title"], baseline.results["title"])
        self.observe("ink")
        self.assertIn("stale", codes(self.evaluate().results["run"]))
        self.facts = replace(self.facts, subjects={**self.facts.subjects, "ink": "Edition 4"})
        self.assertIn("stale", codes(self.evaluate().results["ink"]))
        self.assertIn("pack", self.evaluate().held)


if __name__ == "__main__":
    unittest.main()
