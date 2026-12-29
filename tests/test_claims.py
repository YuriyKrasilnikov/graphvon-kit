"""Check actual SQLite arbitration and crash recovery across local processes."""

from contextlib import closing
from dataclasses import replace
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

import graphvon
from graphvon.claims import Claim, ClaimStore, claim_request
from graphvon.contracts import Refusal


# Each process imports the same package, opens its own connection and waits
# for a request. A trace callback can interrupt a real transaction just
# before COMMIT without adding a fault switch to the product.
_CHILD = """
import json, os, sqlite3, sys
from pathlib import Path
package, path, phase = sys.argv[1:]
sys.path.insert(0, package)
from graphvon.claims import claim_request
from graphvon.contracts import Refusal

if phase == 'before_commit':
    connect = sqlite3.connect
    def interrupt(sql):
        if sql == 'COMMIT':
            os._exit(23)
    def traced(*args, **kwargs):
        db = connect(*args, **kwargs)
        db.set_trace_callback(interrupt)
        return db
    sqlite3.connect = traced

print('ready', flush=True)
try:
    result = claim_request(json.loads(input()), path)
except Refusal:
    print('held')
else:
    if phase == 'after_effect':
        with Path(path).with_name('effect').open('x') as output:
            output.write(result['attempt'])
    if phase in ('after_commit', 'after_effect'):
        os._exit(24)
    print(result['status'])
"""


def observation(**changes):
    return dict({"outcome": "absent", "writer_stopped": True,
                 "no_delayed_delivery": True, "evidence": "recipient inspection"}, **changes)


@unittest.skipUnless(os.name == "posix", "Local POSIX SQLite claims")
class ClaimTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name).resolve() / "store ?#1"
        initialized = claim_request({"version": 1, "operation": "initialize"}, self.path)
        self.assertEqual(initialized["status"], "initialized")
        self.store = ClaimStore(self.path, initialized["source"])
        self.first = Claim("one", "project", "write", "author", ("shared", "file"),
                           "receiver", "initial", basis="order")

    def request(self, operation, **extra):
        return dict(version=1, operation=operation, source=self.store.source, **extra)

    def send(self, claim):
        return self.request("claim", claim=claim.record())

    def children(self, *requests, phase="race", expected=0):
        package = str(Path(graphvon.__file__).resolve().parent.parent)
        processes = []
        try:
            for _ in requests:
                processes.append(subprocess.Popen(
                    [sys.executable, "-I", "-B", "-c", _CHILD, package, str(self.path), phase],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
            for child in processes:
                self.assertEqual(child.stdout.readline(), "ready\n")
            for child, request in zip(processes, requests):
                child.stdin.write(json.dumps(request) + "\n")
                child.stdin.flush()
            results = []
            for child in processes:
                output, errors = child.communicate(timeout=30)
                self.assertEqual(child.returncode, expected, errors)
                results.append(output.strip())
            return results
        finally:
            for child in processes:
                if child.poll() is None:
                    child.kill()
                child.communicate()

    def test_competing_processes_and_independent_progress(self):
        independent = replace(self.first, attempt="other", project="second",
                              worker="peer", targets=("other",))
        for competitor in (self.first, replace(independent, worker="author"),
                           replace(independent, targets=("other", "file")),
                           replace(independent, project="project")):
            with self.subTest(competitor=competitor):
                results = self.children(self.send(self.first), self.send(competitor))
                self.assertCountEqual(results, ["claimed", "held"])
                contenders = (self.first, competitor)
                winner = contenders[results.index("claimed")]
                loser = contenders[results.index("held")]
                self.assertEqual(self.store.inspect(), [dict(winner.record(), release=None)])
                # Claim every resource requested exclusively by the loser.
                worker = "free" if loser.worker == winner.worker else loser.worker
                targets = tuple(sorted(set(loser.targets) - set(winner.targets)))
                self.store.claim(replace(loser, attempt="disjoint", action="separate",
                                         worker=worker, targets=targets))
                self.path = self.path.with_name(self.path.name + "-next")
                self.store = ClaimStore.initialize(self.path)
        self.assertEqual(self.children(self.send(self.first), self.send(independent)),
                         ["claimed", "claimed"])
        self.assertEqual(len(self.store.inspect()), 2)

    def test_commit_boundary_for_claim_and_release(self):
        grant = self.send(self.first)
        self.children(grant, phase="before_commit", expected=23)
        self.assertEqual(self.store.inspect(), [])
        self.children(grant, phase="after_commit", expected=24)
        active = [dict(self.first.record(), release=None)]
        self.assertEqual(self.store.inspect(), active)
        other = replace(self.first, attempt="next", project="other")
        self.assertEqual(self.children(grant, self.send(other)), ["held", "held"])

        release = self.request("release", claim=self.first.record(), release=observation())
        self.children(release, phase="before_commit", expected=23)
        self.assertEqual(self.store.inspect(), active)
        self.assertEqual(self.children(self.send(other)), ["held"])
        self.children(release, phase="after_commit", expected=24)
        self.assertEqual(self.store.inspect()[0]["release"], observation())
        self.assertEqual(self.children(self.send(other)), ["claimed"])
        self.assertEqual(self.children(release), ["held"])
        self.assertIsNone(self.store.inspect()[-1]["release"])

    def test_effect_before_lost_reply_never_grants_replay(self):
        self.children(self.send(self.first), phase="after_effect", expected=24)
        retried = replace(self.first, attempt="second", retry_of="one")
        self.assertEqual(self.children(self.send(retried)), ["held"])
        self.assertEqual(self.path.with_name("effect").read_text(), self.first.attempt)
        self.store.release(self.first, **observation(outcome="present"))
        with self.assertRaises(Refusal):
            self.store.claim(replace(retried, retry_of=None, supersedes="one"))

    def test_malformed_or_conflicting_history_cannot_grant(self):
        self.store.claim(self.first)
        second = replace(self.first, attempt="two", project="second")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO events (claim) VALUES (?)", (json.dumps(second.record()),))
            db.execute("UPDATE source SET total = 2")
        with self.assertRaises(Refusal):
            self.store.inspect()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE events SET claim = 'null' WHERE seq = 2")
        with self.assertRaises(Refusal):
            self.store.claim(replace(second, targets=(), worker="free"))

    def test_complete_matching_release_only(self):
        self.store.claim(self.first)
        for key in ("attempt", "action", "project", "worker", "targets", "basis", "recipient", "intent"):
            different = ("different",) if key == "targets" else "different"
            with self.subTest(key=key), self.assertRaises(Refusal):
                self.store.release(replace(self.first, **{key: different}), **observation())
        for changed in (dict(outcome="unknown"), dict(outcome="failed"), dict(writer_stopped=False),
                        dict(no_delayed_delivery=False), dict(writer_stopped=1), dict(evidence=" ")):
            with self.subTest(changed=changed), self.assertRaises(Refusal):
                self.store.release(self.first, **observation(**changed))
        self.assertEqual(self.store.inspect(), [dict(self.first.record(), release=None)])

    def test_retry_replacement_and_late_results(self):
        self.store.claim(self.first)
        self.store.release(self.first, **observation())
        retry = replace(self.first, attempt="two", retry_of="one", basis="rechecked")
        for invalid in (self.first, replace(retry, retry_of=None), replace(retry, retry_of="older"),
                        replace(retry, retry_of=None, supersedes="one")):
            with self.assertRaises(Refusal):
                self.store.claim(invalid)
        self.store.claim(retry)
        with self.assertRaises(Refusal):
            self.store.release(self.first, **observation(outcome="present"))
        self.store.release(retry, **observation(outcome="present"))
        changed = replace(self.first, attempt="three", supersedes="two",
                          recipient="new recipient", intent="new effect")
        for invalid in (replace(changed, supersedes=None), replace(changed, supersedes="one"),
                        replace(changed, supersedes=None, retry_of="two")):
            with self.assertRaises(Refusal):
                self.store.claim(invalid)
        self.store.claim(changed)
        self.store.release(changed, **observation(outcome="present"))
        with self.assertRaises(Refusal):
            self.store.claim(replace(self.first, attempt="four", supersedes="three"))
        self.assertEqual([row["attempt"] for row in self.store.inspect()], ["one", "two", "three"])

    def test_missing_replaced_or_conflicting_source(self):
        with self.assertRaises(Refusal):
            ClaimStore.initialize(self.path)
        old = self.path.with_name("original")
        self.path.rename(old)
        for operation in (self.store.inspect, lambda: self.store.claim(self.first)):
            with self.assertRaises(Refusal):
                operation()
            self.assertFalse(self.path.exists())
        shutil.copy2(old, self.path)
        with self.assertRaises(Refusal):
            self.store.claim(self.first)
        self.path.unlink()
        other = ClaimStore.initialize(self.path)
        with self.assertRaises(Refusal):
            self.store.claim(self.first)
        self.assertEqual(other.inspect(), [])
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO source SELECT * FROM source")
        with self.assertRaises(Refusal):
            other.inspect()

    def test_incomplete_history_is_never_empty(self):
        self.store.claim(self.first)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM events")
        with self.assertRaises(Refusal):
            self.store.inspect()
        with self.assertRaises(Refusal):
            self.store.claim(self.first)

    def test_private_storage_and_failed_initialization(self):
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.path.chmod(0o644)
        with self.assertRaises(Refusal):
            self.store.inspect()
        self.path.chmod(0o600)
        alias = self.path.with_name("alias")
        alias.hardlink_to(self.path)
        with self.assertRaises(Refusal):
            self.store.inspect()
        alias.unlink()
        alias.symlink_to(self.path)
        with self.assertRaises(Refusal):
            ClaimStore(alias, self.store.source).inspect()
        alias.unlink()
        self.path.parent.chmod(0o755)
        with self.assertRaises(Refusal):
            ClaimStore.initialize(alias)
        self.path.parent.chmod(0o700)
        Path(str(alias) + "-journal").touch()
        with self.assertRaises(Refusal):
            ClaimStore.initialize(alias)
        self.assertFalse(alias.exists())

    def test_json_contract_does_not_accept_instruction_or_approval_fields(self):
        grant = self.send(self.first)
        for invalid in (dict(grant, version=True), dict(grant, approved=True), dict(grant, source="other"),
                        dict(grant, claim=None), dict(grant, operation="approve")):
            with self.assertRaises(Refusal):
                claim_request(invalid, self.path)
        for changes in (dict(targets="file"), dict(targets=["a", "a"]), dict(worker=" "),
                        dict(recipient="receiver\n"), dict(retry_of=1), dict(intent=None)):
            with self.assertRaises(Refusal):
                claim_request(dict(grant, claim=dict(grant["claim"], **changes)), self.path)
        self.assertEqual(self.store.inspect(), [])
        self.assertEqual(claim_request(grant, self.path),
                         dict(status="claimed", source=self.store.source, attempt="one"))
        report = claim_request(self.request("inspect"), self.path)
        self.assertEqual(report, dict(status="observed", source=self.store.source,
                                      attempts=[dict(self.first.record(), release=None)]))
