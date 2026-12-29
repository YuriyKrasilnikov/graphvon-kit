"""Exercise the project practices using in-memory applications and disposable Git roots.

The method consumes observations. These examples do not attest to a human
decision, automatic skill discovery or trust in a running client.
"""

from dataclasses import replace
import json
from pathlib import Path
import shlex
import unittest
from unittest.mock import Mock

import yaml

from graphvon.method import Evidence, Facts, parse_method, resolve

if __package__:
    from .test_adoption import AdoptionFixture, sha, write
else:
    from test_adoption import AdoptionFixture, sha, write


ROOT = Path(__file__).resolve().parents[1]


class OwnershipTests(unittest.TestCase):
    def compare(self, project, owner, condition, practice, expected, trials):
        method = parse_method(f"""
version = 1
[sources.policy]
revision = "1"
owner = "{project} maintainer"
[requirements.{project}]
source = "policy"
condition = "{condition}"
scopes = ["{project}"]
operations = ["deliver"]
applies = "required"
reason = "The consumer relies on the original decision."
acceptor = "{project} maintainer"
revisit = "A consumer or owner changes."
state_owner = "{owner}"
[practices.trace]
requirement = "{project}"
source = "policy"
decision = "selected"
view = "Implementation and observed calls"
consumer = "{project} reviewer"
owner = "Tester"
mechanism = "{practice}"
version = "1"
mode = "local"
state_owner = "{owner}"
check = "Compare results and actual dependencies after a change at the owner."
""")
        observations = {}
        for subject, exercise, should_pass in trials:
            with self.subTest(project=project, subject=subject):
                facts = Facts({"policy": "1"}, {practice: "1"}, {project: subject}, observations)
                row = resolve(method, project, facts).results[project]
                if observations:
                    self.assertIn("stale", {h.code for h in row.holds})
                actual = exercise()
                entry = Evidence(row.basis, "pass" if actual == expected else "fail",
                                 "Fixture", repr(actual), "Single session only.")
                observations = {project: entry}
                report = resolve(method, project, replace(facts, evidence=observations))
                self.assertEqual(report.available, ("deliver",) if should_pass else ())
                self.assertEqual(report.held, () if should_pass else ("deliver",))
                if not should_pass:
                    self.assertEqual({h.code for h in report.results[project].holds}, {"fail"})

    def test_report_export_can_hide_a_raw_dependency_even_when_the_text_matches(self):
        def sample(decode, export):
            load = Mock(return_value={"title": "Costs", "subtitle": "EUR"})

            def read():
                return decode(load())

            preview = " ".join(read())
            result = export(read, load)
            return preview, result, load.call_count

        def store(row):
            return row["title"], row.get("caption", row.get("subtitle", ""))

        def with_helper(row):
            def caption():
                return row["caption"] if "caption" in row else row["subtitle"]
            return row["title"], caption()

        def regular(read, load):
            return ",".join(read())

        def extra_read(read, load):
            title, caption = read()
            return title + "," + (load().get("subtitle") or caption)

        expected = ("Costs EUR", "Costs,EUR", 2)
        self.assertEqual(sample(store, extra_read)[:2], expected[:2])

        def override(row):
            return row["title"], "USD"

        self.assertEqual(sample(override, regular)[:2], ("Costs USD", "Costs,USD"))
        self.assertEqual(sample(override, extra_read)[1], "Costs,EUR")
        self.compare("reports", "Report store", "Only the store interprets saved captions.",
                     "case-comparison", expected, [
            ("Store", lambda: sample(store, regular), True),
            ("Hidden dependency", lambda: sample(store, extra_read), False),
            ("Private decoder", lambda: sample(with_helper, regular), True),
        ])

    def test_ticket_quotes_survive_a_price_change_and_new_requests_use_the_new_price(self):
        def sample(issue, record=dict):
            price = 12
            quote = Mock(side_effect=lambda: price)
            accepted = record()
            first = issue(accepted, "A", quote)
            price = 15
            retry = issue(accepted, "A", quote)
            second = issue(accepted, "B", quote)
            return (first, retry, second), quote.call_count, dict(accepted)

        def once(accepted, key, quote):
            if key not in accepted:
                accepted[key] = quote()
            return accepted[key]

        def in_order(accepted, key, quote):
            for ticket, amount in accepted:
                if ticket == key:
                    return amount
            amount = quote()
            accepted.append((key, amount))
            return amount

        def duplicate(accepted, key, quote):
            return accepted.setdefault(key, quote())

        def unrecorded(accepted, key, quote):
            return quote()

        expected = ((12, 12, 15), 2, {"A": 12, "B": 15})
        self.assertEqual(sample(duplicate)[0], expected[0])
        self.assertEqual(sample(unrecorded)[2], {})
        self.compare("tickets", "Ticket desk", "Decide each price once per request.",
                     "transaction-review", expected, [
            ("Accepted quotes", lambda: sample(once), True),
            ("Repeated pricing", lambda: sample(duplicate), False),
            ("No state owner", lambda: sample(unrecorded), False),
            ("Ordered ledger", lambda: sample(in_order, list), True),
        ])


class PracticeTrials(AdoptionFixture):
    real_git_provider = True

    def example(self, heading):
        guide = (ROOT / "docs/method/README.md").read_text(encoding="utf-8")
        section = guide.split("### " + heading + "\n", 1)[1].split("\n### ", 1)[0]
        return json.loads(section.split("~~~json\n", 1)[1].split("\n~~~", 1)[0])

    def test_skill_replacement_needs_a_fresh_binding_and_preserves_local_files(self):
        selection = self.example("Review saved reports with a project skill")
        name, = selection["skills"]
        role = selection["skills"][name]
        source = (ROOT / ".agents/skills/graphvon-adopt/SKILL.md").read_text(encoding="utf-8")
        example = source.split("```markdown\n", 1)[1].split("\n```", 1)[0]
        _, header, body = example.split("---", 2)
        metadata = yaml.safe_load(header)
        self.assertEqual(metadata["name"], name)
        self.assertTrue(metadata["description"])
        self.assertIn("reports/policy.md", body)
        skill = write(self.root / role["path"], example + "\n")
        role["sha256"] = sha(skill)
        key = "skill:" + name
        write(self.selection, json.dumps(selection))
        self.assertEqual(self.cli("plan")["items"][key]["action"], "reuse")
        self.assertFalse(self.method.exists())
        self.assertEqual(self.change()["results"][key], "reused")
        self.assertEqual(self.cli("verify")["execution"][key], "unobserved")
        self.change("remove", key)
        self.assertEqual(sha(skill), role["sha256"])
        write(skill, example + "\nInclude the previous writer's fixture.\n")
        self.assertIn(key, self.change("apply", key, status=1)["blocked"])
        role["sha256"] = sha(skill)
        write(self.selection, json.dumps(selection))
        self.assertEqual(self.change()["results"][key], "reused")
        self.assertEqual(self.cli("verify")["execution"][key], "unobserved")
        self.change("remove")
        self.assertEqual(sha(skill), role["sha256"])

    def test_registered_client_command_checks_the_project_form_without_git_events(self):
        selection = self.example("Keep a form available during client edits")
        write(self.selection, json.dumps(selection))
        self.supply_completion()
        self.assertEqual(self.change()["results"]["codex"], "applied")
        self.assertEqual(json.loads(self.profile.read_text())["selected_events"], [])
        definition, = json.loads(self.client.read_text())["hooks"]["PreToolUse"]
        self.assertEqual(definition["matcher"], "^apply_patch$")
        handler, = definition["hooks"]
        command = shlex.split(handler["command"])
        self.assertEqual(command, [self.python, "-I", "-B", "-m", "graphvon.ai_docs"])

        def invoke(body):
            event = {"hook_event_name": "PreToolUse", "tool_name": "apply_patch",
                     "cwd": str(self.root), "tool_input": {
                         "command": f"*** Begin Patch\n{body}\n*** End Patch\n"}}
            return json.loads(self.run_process(command, data=json.dumps(event)).stdout)

        form = selection["templates"]["guide"]
        before = sha(self.root / form)
        self.assertEqual(invoke("*** Add File: task.txt\n+Read the guide."), {})
        denial = invoke(f"*** Delete File: {form}")["hookSpecificOutput"]
        self.assertEqual(denial["permissionDecision"], "deny")
        self.assertIn("required template guide", denial["permissionDecisionReason"])
        self.assertEqual(sha(self.root / form), before)
        self.assertEqual(self.cli("verify")["execution"]["codex"], "unobserved")
        self.client.rename(self.base / "disconnected.json")
        self.assertIn("codex", self.cli("verify", status=1)["gaps"])

    def test_rules_distinguish_index_message_and_actual_invocation(self):
        selection = self.example("Check the staged guide and the message in Git")
        write(self.selection, json.dumps(selection))
        neighbor = write(self.hooks / "post-commit", "#!/bin/sh\necho observed >> .git/after\n", 0o755)
        original = sha(neighbor)
        self.assertFalse(self.change()["blocked"])
        form = selection["templates"]["guide"]
        guide = write(self.root / "Guide.md", "# Recovery\nRestore the original report.\n")
        self.git("add", "--", "Guide.md", form, ".graphvon/method.toml", ".graphvon/GRAPHVON-LICENSE")
        good = "Explain how to recover reports\n\nVerification: Reopened the earlier report."

        def commit(message, status=0):
            return self.run_process(["git", "-c", "user.name=Recipient", "-c",
                                     "user.email=recipient@example.invalid", "commit", "-qm", message],
                                    status=status).stderr

        first = commit(good)
        self.assertIn("graphvon pre-commit: passed", first)
        self.assertIn("graphvon commit-msg: passed", first)
        head = self.git("rev-parse", "HEAD")
        self.git("rm", "--cached", "--", form)
        self.assertIn("Required template guide", commit(good, 1))
        self.assertTrue((self.root / form).is_file())
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.git("add", "--", form)
        write(guide, "# Lost heading\n")
        self.git("add", "--", "Guide.md")
        write(guide, "# Recovery\nRestore and verify both views.\n")
        self.assertIn("lacks heading 'Recovery'", commit(good, 1))
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.git("add", "--", "Guide.md")
        self.assertIn("Missing commit section 'Verification'", commit("Explain recovery", 1))
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        commit(good)
        self.assertEqual(self.git("show", "HEAD:Guide.md"), guide.read_text())
        self.assertEqual(self.git("show", "-s", "--format=%B", "HEAD").strip(), good)
        self.assertEqual((self.root / ".git/after").read_text().splitlines(), ["observed"] * 2)
        self.assertEqual(sha(neighbor), original)
        (self.hooks / "commit-msg").rename(self.base / "disconnected")
        self.assertIn("commit-msg", self.cli("verify", status=1)["gaps"])

    def test_one_local_event_cannot_claim_shared_coverage(self):
        selection = self.example("Check the staged guide and the message in Git")
        selection.pop("documents")
        selection["handlers"] = {"commit-msg": None}
        write(self.selection, json.dumps(selection))
        shared = self.cli("plan", "--shared-python", self.python)
        self.assertIn("two supplied handlers", shared["items"]["commit-msg"]["reason"])
        self.assertFalse(self.change()["blocked"])
        self.assertFalse((self.hooks / "pre-commit").exists())
        self.git("add", "--", selection["templates"]["guide"], ".graphvon/method.toml")
        message = write(self.base / "message", "Explain recovery\n")
        self.git("hook", "run", "commit-msg", "--", str(message), status=1)
        write(message, "Explain recovery\n\nVerification: Reopened both views.\n")
        self.git("hook", "run", "commit-msg", "--", str(message))
