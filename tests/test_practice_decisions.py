"""Local practice decisions at the reservation CLI, using disposable recipient files.

The project owner, reviewer and sender are synthetic roles. The reservation,
output, readback, restart and count of source reads are real. No feedback
collection or network access is needed for this path.
"""

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import graphvon
from graphvon.claims import Claim, ClaimStore
from graphvon.evidence_check import main
from graphvon.evidence_contracts import identity


_SCOPE = ("project", "action", "owner", "recipient", "requirement", "revision")
_INVENTORY = "GRAPHVON_PRACTICE_INVENTORY"
_HASH = "GRAPHVON_PRACTICE_INVENTORY_SHA256"


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return sha256(path.read_bytes()).hexdigest()


class PracticeDecisions(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, {"HOME": str(self.root), "PATH": os.defpath}, clear=True))
        self.db = self.root / "reservations.db"
        self.store = ClaimStore.initialize(self.db)
        self.inventory = self.root / "owner.json"
        self.decision = self.root / "reports.json"
        self.rule = dict(project="reports", action="summarize", owner="report lead", recipient="accounts",
                         requirement="review source reads", revision="r1", reviewer="external reader",
                         decision=str(self.decision), receipt=None)
        self.peer = dict(project="billing", action="invoice", owner="billing lead",
                         recipient="purchasing", requirement=None)
        self.worker = "report writer"
        self.policy = dict(
            practice="separate count and total", version="1", owner=self.rule["owner"],
            recipient=self.rule["recipient"], requirement=self.rule["requirement"],
            basis=identity("graphvon.practice.scope.v1", [self.rule[key] for key in _SCOPE]),
            choice="keep", observation="The first small batch was read twice and its total matched.",
            alternatives=[dict(practice="precomputed total", observation="The supplier sends no total.")],
            reason="Retain the two independent checks while the supplier sends only individual rows.",
            next_check="Count source reads and compare the independently known total on the next batch.",
            revisit="Reconsider when both checks can share a verified input.", support="observed",
        )
        self.claim = Claim("first", "reports", "summarize", self.worker, (str(self.root / "first.txt"),),
                           "accounts", "batch one", basis="first shipment").record()
        self.invoice = self.root / "invoice.txt"
        self.neighbor = Claim("neighbor", "billing", "invoice", "billing writer", (str(self.invoice),),
                              "purchasing", "invoice one", basis="accepted price").record()

    def cli(self, *args, code=0, restart=False):
        if restart:
            source = Path(graphvon.__file__).resolve().parent.parent
            run = ("import sys; sys.path.insert(0, sys.argv.pop(1)); "
                   "from graphvon.evidence_check import main; raise SystemExit(main())")
            result = subprocess.run([sys.executable, "-I", "-B", "-c", run, source, *args],
                                    cwd=self.root, text=True, capture_output=True, timeout=60)
            actual, output, error = result.returncode, result.stdout, result.stderr
        else:
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                actual = main(list(map(str, args)))
            output, error = out.getvalue(), err.getvalue()
        self.assertEqual(error, "")
        self.assertEqual(actual, code, output)
        return json.loads(output)

    def select(self, *rules):
        digest = write(self.inventory, dict(version=1, source=self.store.source, actions=list(rules)))
        os.environ.update({_INVENTORY: str(self.inventory), _HASH: digest})

    def approve(self, decision):
        # Supply the owner's expected digest independently of the CLI response.
        write(self.decision, decision)
        self.rule["receipt"] = identity("graphvon.practice.decision.v1", decision)
        self.select(self.rule, self.peer)

    def reservation(self, operation, *, code=0, restart=False, **data):
        request = self.root / "operation.json"
        write(request, dict(version=1, source=self.store.source, operation=operation, **data))
        mode = [] if operation == "inspect" else ["--write", operation]
        return self.cli("reservations", "--store", self.db, "--input", request, *mode, code=code, restart=restart)

    def held(self, claim):
        before = self.store.inspect()
        result = self.reservation("claim", claim=claim, code=1)
        self.assertEqual(result["status"], "held")
        for key in ("owner", "reason", "next"):
            self.assertTrue(result[key].strip())
        self.assertEqual(self.store.inspect(), before)

    def release(self, claim, evidence):
        result = self.reservation("release", claim=claim, release=dict(
            outcome="present", writer_stopped=True, no_delayed_delivery=True, evidence=evidence))
        self.assertEqual(result["status"], "released")

    def verify(self, path, *, code=0, restart=False):
        result = self.cli("practice", "--store", self.db, "--input", path, code=code, restart=restart)
        self.assertEqual(result["status"], "verified" if not code else "held")

    def issue_invoice(self):
        result = self.reservation("claim", claim=self.neighbor)
        self.assertEqual(result["status"], "claimed")
        saved = self.store.inspect()[-1]
        self.assertEqual((saved["project"], saved["recipient"]), ("billing", "purchasing"))
        self.assertEqual(saved["targets"], [str(self.invoice)])
        self.invoice.write_bytes(b"EUR 15.00\n")
        received = self.invoice.read_bytes()
        self.assertEqual(received, b"EUR 15.00\n")
        self.release({k: v for k, v in saved.items() if k != "release"}, sha256(received).hexdigest())
        return self.store.inspect()[-1]

    def test_partial_host_selection_names_the_action_and_preserves_the_neighbor(self):
        self.approve(self.policy)
        neighbor = self.issue_invoice()
        before = self.db.read_bytes()
        for missing in (_INVENTORY, _HASH):
            with self.subTest(missing=missing), patch.dict(os.environ):
                del os.environ[missing]
                held = self.reservation("claim", claim=self.claim, code=1)
                self.assertEqual((held["status"], held["action"]), ("held", self.claim["action"]))
                self.assertEqual(held["owner"], "Project inventory owner")
                self.assertTrue(held["reason"].strip() and held["next"].strip())
                self.assertNotIn(self.rule["receipt"], json.dumps(held))
                self.assertEqual(self.db.read_bytes(), before)
                self.assertEqual(self.store.inspect(), [neighbor])
        # Restoring the pair enables the very same request, without a new attempt.
        result = self.reservation("claim", claim=self.claim)
        self.assertEqual(result["status"], "claimed")
        self.assertEqual(self.store.inspect(), [neighbor, dict(result["claim"], release=None)])

    def test_keep_requires_a_real_alternative_and_independent_current_scope(self):
        rule = self.root / "rule.json"
        write(rule, {key: self.rule[key] for key in _SCOPE})
        expected = self.cli("practice", "--input", rule, "--basis")
        self.assertEqual(expected["basis"], self.policy["basis"])
        write(self.decision, self.policy)
        proposal = self.cli("practice", "--input", self.decision)
        self.assertEqual(proposal["choice"], "keep")
        self.assertEqual(self.store.inspect(), [])
        self.select(self.rule, self.peer)  # A proposal cannot supply its own approval.
        self.held(self.claim)

        for invalid in ([], [dict(practice=" ", observation="No inputs.")],
                        [dict(practice=self.policy["practice"], observation="Same check.")]):
            with self.subTest(alternatives=invalid):
                # Even an inventory naming these exact bytes cannot make the decision usable.
                self.approve(dict(self.policy, alternatives=invalid))
                self.held(self.claim)
        for unconfirmed in ("reported", "unknown"):
            self.approve(dict(self.policy, support=unconfirmed))
            self.held(self.claim)
        self.approve(self.policy)
        for change in (dict(revision="r2"), dict(reviewer=self.worker), dict(requirement="delivery speed")):
            with self.subTest(change=change):
                self.select(dict(self.rule, **change), self.peer)
                self.held(self.claim)
        self.select(self.rule, self.peer)
        self.held(dict(self.claim, recipient="different accounts"))
        write(self.decision, dict(self.policy, choice="replace"))
        self.held(self.claim)

    def test_interrupted_reservation_can_be_settled_but_not_retried_after_revocation(self):
        self.approve(self.policy)
        initial = self.reservation("claim", claim=self.claim)["claim"]
        # The sender stopped after reserving. Reopen the original database,
        # independently inspect the destination, and settle that exact attempt.
        self.select(dict(self.rule, receipt=None), self.peer)
        active, = self.reservation("inspect", restart=True)["attempts"]
        self.assertEqual(active, dict(initial, release=None))
        self.assertFalse(Path(initial["targets"][0]).exists())
        release = dict(outcome="absent", writer_stopped=True, no_delayed_delivery=True,
                       evidence="The sole local writer stopped before creating the recipient file.")
        result = self.reservation("release", claim=initial, release=release)
        self.assertEqual(result["status"], "released")
        retry = dict(self.claim, attempt="retry", retry_of=self.claim["attempt"])
        self.held(retry)
        self.approve(self.policy)
        _, note, _ = self.execute_batch(retry, [1, 2, 3], 6)
        self.assertNotEqual(note["claim"]["basis"], initial["basis"])
        earlier, current = self.store.inspect()
        self.assertEqual(earlier, dict(initial, release=release))
        self.assertEqual(current["retry_of"], earlier["attempt"])

    def test_missing_obligation_and_withdrawal_leave_a_separate_service_available(self):
        self.select(self.peer)
        self.held(self.claim)
        self.approve(self.policy)
        self.decision.unlink()
        self.held(self.claim)
        self.approve(self.policy)
        self.select(dict(self.rule, receipt=None), self.peer)
        self.held(self.claim)
        independent = self.issue_invoice()
        row, = self.reservation("inspect", restart=True)["attempts"]
        self.assertEqual(row, independent)
        self.assertEqual((row["project"], row["intent"]), ("billing", "invoice one"))
        self.assertEqual(row["recipient"], self.peer["recipient"])
        self.assertEqual(row["release"]["outcome"], "present")

    def execute_batch(self, claim, amounts, expected_total):
        """Run the reserved operation on new input and independently read the recipient."""
        destination = Path(claim["targets"][0])
        source = self.root / (claim["attempt"] + ".csv")
        source.write_text("\n".join(map(str, amounts)) + "\n")
        result = self.reservation("claim", claim=claim)
        self.assertEqual(result["status"], "claimed")
        self.assertEqual(result["receipt"], self.rule["receipt"])
        applied = result["claim"]
        self.assertEqual(applied["intent"], claim["intent"])
        self.assertNotEqual(applied["basis"], claim["basis"])
        self.assertEqual(self.store.inspect()[-1], dict(applied, release=None))
        self.assertFalse(destination.exists())

        reads = []

        def batch():
            reads.append(source)
            return list(map(int, source.read_text().splitlines()))

        chosen = json.loads(self.decision.read_bytes())
        self.assertEqual(identity("graphvon.practice.decision.v1", chosen), result["receipt"])
        rows = batch()
        if chosen["practice"] == "separate count and total":
            total = sum(batch())
        elif chosen["practice"] == "one validated input":
            total = sum(rows)
        else:
            self.fail("Unexpected project choice")
        destination.write_text(f"{len(rows)} rows, total {total}\n")
        observed = destination.read_text()
        self.assertEqual(observed, f"{len(amounts)} rows, total {expected_total}\n")
        evidence = self.root / (claim["attempt"] + "-observation.json")
        note = dict(version=1, source=self.store.source, claim=applied, receipt=result["receipt"],
                    reviewer=self.rule["reviewer"],
                    observation=f"Read {observed.strip()} at the recipient after {len(reads)} source reads.")
        digest = write(evidence, note)
        self.verify(evidence, code=1)
        self.release(applied, digest)
        self.verify(evidence)
        return evidence, note, reads

    def test_later_batch_updates_only_its_practice_and_requires_recipient_evidence(self):
        self.approve(self.policy)
        first, observation, original = self.execute_batch(self.claim, [4, 7, 5], 16)
        self.assertEqual(len(original), 2)
        self.verify(first, restart=True)
        saved = first.read_bytes()
        for changes in (dict(reviewer=self.worker), dict(receipt="f" * 64),
                        dict(claim=dict(observation["claim"], recipient="elsewhere"))):
            write(first, dict(observation, **changes))
            self.verify(first, code=1)
        first.write_bytes(saved)

        neighbor = self.issue_invoice()
        replacement = dict(self.policy, choice="replace", version="2", practice="one validated input",
                           observation="The previous three-row batch required two source reads.",
                           alternatives=[dict(practice=self.policy["practice"], observation="Two reads.")],
                           reason="Use one immutable input for both checks and compare the result independently.")
        self.approve(replacement)
        self.verify(first, code=1)
        next_claim = dict(self.claim, attempt="second", intent="batch two", basis="second shipment",
                          targets=[str(self.root / "second.txt")], supersedes=self.claim["attempt"])
        second, _, changed = self.execute_batch(next_claim, [6, 8, 3], 17)
        self.assertEqual((len(original), len(changed)), (2, 1))
        self.verify(second, restart=True)
        self.select(dict(self.rule, receipt=None), self.peer)
        self.verify(second, code=1)
        self.held(dict(next_claim, attempt="third", intent="batch three", supersedes="second"))
        observed = self.reservation("inspect")["attempts"]
        self.assertEqual(observed[1], neighbor)
        self.assertEqual(self.invoice.read_bytes(), b"EUR 15.00\n")
        self.assertEqual(len(observed), 3)
        self.assertFalse((self.root / ".local/state/graphvon/feedback").exists())

    def test_previous_request_without_project_inventory_stays_local(self):
        self.assertNotIn(_INVENTORY, os.environ)
        result = self.reservation("claim", claim=self.claim)
        self.assertEqual(result["status"], "claimed")
        self.assertEqual(self.store.inspect(), [dict(self.claim, release=None)])
        self.assertNotIn("receipt", result)


if __name__ == "__main__":
    unittest.main()
