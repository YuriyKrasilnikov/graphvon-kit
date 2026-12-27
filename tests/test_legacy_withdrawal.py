"""Check the narrow maintenance command without launching an original interpreter."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from graphvon import adopt, transition


class OriginalWithdrawalTests(unittest.TestCase):
    inputs = ["--bundle", "/original", "--material-python", "/local/bin/python",
              "--profile", "/selection", "--shared-python", "/common/bin/python"]
    approval = ["--plan", "a" * 64, "--coordinated", "--shared-owner"]

    def test_incomplete_or_nonwithdrawal_calls_stop_before_inspection(self):
        calls = [[name, *self.inputs] for name in ("apply", "verify", "inspect")]
        calls.extend([
            ["plan", *self.inputs[:-2]],
            ["plan", *self.inputs[:4], *self.inputs[6:]],
            ["plan", *self.inputs, "--method", "method.toml"],
            ["plan", "--bundle", "/original", "--client-bundle", "/retained"],
            ["remove", *self.inputs, *self.approval, "--only", "profile"],
            ["remove", *self.inputs, *self.approval[:-1]],
            ["remove", *self.inputs, *self.approval[:2], "--shared-owner"],
            ["remove", *self.inputs, *self.approval[2:]],
        ])
        with patch.object(adopt.Runtime, "selected") as selected, redirect_stderr(StringIO()):
            for args in calls:
                with self.subTest(args=args), self.assertRaises(SystemExit) as exit_status:
                    adopt.main(args)
                self.assertEqual(exit_status.exception.code, 2)
            selected.assert_not_called()

    def test_retain_client_pair_keeps_the_original_route(self):
        with (patch.object(adopt.Runtime, "selected") as command, patch.object(adopt.Runtime, "probe") as probe,
              patch.object(adopt, "Plan") as plan, patch.object(adopt, "_OriginalWithdrawal") as maintenance,
              redirect_stdout(StringIO())):
            plan.return_value.preview.return_value = {}
            self.assertEqual(adopt.main(["plan", *self.inputs, "--client-bundle", "/retained"]), 0)
            maintenance.assert_not_called()
            probe.assert_called_once_with(Path("/local/bin/python"))
            self.assertIs(plan.call_args.args[2], probe.return_value)
            self.assertIs(plan.call_args.kwargs["client_runtime"], command.return_value)
            self.assertEqual(plan.call_args.kwargs["client_bundle"], Path("/retained"))

    def test_unknown_manifest_and_inconsistent_version_never_start_an_executor(self):
        for sha, version in [("0" * 64, "0.4.1"), (transition.DIRECT_041, "0.5.0"),
                             (transition.DIRECT_050, "0.4.1")]:
            with (self.subTest(sha=sha), patch.object(adopt.Runtime, "selected"),
                  patch.object(adopt, "Bundle", return_value=SimpleNamespace(sha=sha, version=version)),
                  patch.object(adopt.subprocess, "run") as run, redirect_stderr(StringIO()) as error):
                self.assertEqual(adopt.main(["plan", *self.inputs]), 2)
                self.assertIn("verified original", error.getvalue())
                run.assert_not_called()

    def test_original_shared_profile_and_selected_inventory_are_required(self):
        plan = adopt._OriginalWithdrawal.__new__(adopt._OriginalWithdrawal)
        plan.selection = SimpleNamespace(handlers=dict.fromkeys(adopt.EVENTS), codex=True)
        plan.codex_settings = None
        profile = SimpleNamespace(target="graphvon/adoption/profile.json", owner="graphvon",
                                  phase="installed", dependencies={"shared_git": "a" * 64})
        for entries in [{}, {"profile": profile}, {"profile": profile, "pre-commit": object()}]:
            with (self.subTest(keys=list(entries)), patch.object(adopt.Plan, "_read_journal",
                  return_value=SimpleNamespace(legacy=False, entries=entries)), self.assertRaises(adopt.Refusal)):
                plan._read_journal()

    def test_original_inputs_are_bound_to_removal_only_and_rechecked(self):
        plan = adopt._OriginalWithdrawal.__new__(adopt._OriginalWithdrawal)
        plan.profile = Path("/selection")
        plan.checkout = SimpleNamespace(root=Path("/checkout"))
        plan.codex_settings = None
        plan._evidence = {"installation": {"instances": "a" * 64}}
        with patch.object(adopt.Plan, "_snapshot", return_value={}):
            plan.snapshot = plan._snapshot()
        plan.removal_id = "b" * 64
        self.assertEqual(plan.preview(), {"original_withdrawal": plan._evidence, "removal_id": plan.removal_id})
        with (patch.object(adopt.Plan, "_current_bundle"),
              patch.object(plan, "_observe", return_value={"installation": {"instances": "c" * 64}}),
              self.assertRaisesRegex(adopt.Refusal, "changed")):
            plan._current_bundle()
        with patch.object(adopt.Plan, "change") as change:
            for operation, only in [("apply", None), ("remove", ["profile"])]:
                with self.subTest(operation=operation), self.assertRaises(adopt.Refusal):
                    plan.change(operation, plan.removal_id, only, shared_owner=True, coordinated=True)
            change.assert_not_called()


if __name__ == "__main__":
    unittest.main()
