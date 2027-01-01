"""Offline transfer of one shared Git executor and two independent local selections."""

from dataclasses import asdict
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import test_obtain as entry
finally:
    del sys.path[0]


SOURCE = "1.0.1"
TARGET = "1.0.2"

# End only the selected child at a real publication boundary. Neither the
# installed package nor the subsequent resume process contains this injection.
INTERRUPT = """
import os
from pathlib import Path
from graphvon import manage_transfer
from graphvon.adoption_state import SharedPair

def interrupt():
    (Path(owner).parent / 'interrupted').write_text(point)
    os._exit(47)

if Path.cwd() == Path(owner):
    if point == 'peer-removed':
        update = SharedPair.update_selection
        def remove_then_stop(pair, local, *, removing):
            update(pair, local, removing=removing)
            if removing and local.root == Path(peer):
                interrupt()
        SharedPair.update_selection = remove_then_stop
    else:
        publish = manage_transfer._publish_pair
        def stop_at_receipt(*args, **kwargs):
            if point == 'receipt-saved':
                publish(*args, **kwargs)
            interrupt()
        manage_transfer._publish_pair = stop_at_receipt
"""


class SharedPermissionTests(unittest.TestCase):
    git = entry.ObtainTests.git
    supply_release = entry.ObtainTests.supply_release
    install_preview = entry.EarlierObtainTests.install_preview

    @classmethod
    def setUpClass(cls):
        cls.fixtures = {v: entry.fixture(v, False) for v in (SOURCE, TARGET)}

    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.base / "user"
        self.storage = self.home / ".local/share/graphvon/releases"
        self.supply = self.base / "supply"
        self.caller = self.base / "operator"
        tools = self.base / "tools"
        for folder in (self.home, self.supply, self.caller, tools):
            folder.mkdir(mode=0o700)
        for name in ("git", "uv"):
            (tools / name).symlink_to(shutil.which(name))
        if wheel := os.environ.get("GRAPHVON_TEST_PYYAML_WHEEL"):
            shutil.copyfile(wheel, self.supply / Path(wheel).name)
            cache = self.base / "cache"
        else:
            cache = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()
        self.env = {
            "HOME": str(self.home), "CODEX_HOME": str(self.home / ".codex"), "PATH": str(tools),
            "UV_OFFLINE": "1", "UV_PYTHON_DOWNLOADS": "never", "UV_CACHE_DIR": str(cache),
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_NO_LAZY_FETCH": "1",
            "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C", "TMPDIR": str(self.base),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        self.expected = {}
        self.manifests = {}

    def executor(self, version):
        self.preview = self.fixtures[version]
        record = self.supply_release(self.preview)
        self.expected[version] = asdict(entry.obtain.Release.select(self.preview[0], version, False))
        bundle, python = self.install_preview(self.base / version, version)
        self.manifests[version] = bundle.sha
        return record, python

    def command(self, root, *args, status=0, reply=None, program=None):
        result = subprocess.run([program or self.operator, *args], cwd=root, env=self.env, input=reply,
                                stdin=subprocess.DEVNULL if reply is None else None,
                                capture_output=True, text=True, timeout=540)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result

    def manage(self, *args, root=None, status=0):
        return json.loads(self.command(root or self.caller, "manage", *args, status=status).stdout)

    def retained(self):
        return (entry.snapshot(self.inactive), entry.snapshot(self.locations[self.inactive]),
                entry.snapshot(self.caller),
                self.git(self.primary, "worktree", "list", "--porcelain", "-z").stdout,
                [entry.snapshot(root / ".graphvon") for root in self.selected],
                [(self.locations[root] / name).read_bytes() for root in self.selected for name in ("HEAD", "index")])

    def verify(self, version, executor, plan_id=None):
        common = self.locations[self.primary]
        shared = common / "graphvon-shared/pair/state.json"
        retained = [shared]
        if plan_id is not None:
            retained.append(self.receipt(plan_id, verified=True))
        pair = json.loads(shared.read_bytes())["items"]
        self.assertEqual(set(pair), set(entry.obtain.EVENTS))
        binding = entry.adoption_state.SharedPair(common)
        binding.check_slots()
        self.assertEqual(len(binding.members), 2 * len(self.selected))
        for event, row in pair.items():
            self.assertEqual((row["version"], row["phase"]), (version, "installed"))
            self.assertIn(str(executor), (common / "hooks" / event).read_text())
            retained.append(common / "hooks" / event)
        homes = set()
        for root in self.selected:
            checkout = entry.obtain.Checkout.discover(root)
            self.assertTrue(binding.selected(entry.adoption_state.Journal(root, checkout.git_dir)))
            initial = self.storage / entry.obtain._scope(checkout)
            selection = entry.obtain._Choice.load(initial)
            selection.check()
            retained.extend((checkout.profile, checkout.profile.parent / "state.json"))
            if version == TARGET:
                retained.extend((selection.folder / "choice.json", selection.receipt_path))
                self.assertFalse(initial.with_suffix(".upgrade").exists())
            for key in selection.pins:
                selection.check_pin(key)
                retained.append(selection.home(key) / "pin.json")
            active = selection.home(selection.active)
            homes.add(active)
            self.assertEqual(entry.obtain._record(active, "pin.json")["release"], self.expected[version])
            self.assertEqual(entry.build.sha256((active / "bundle/manifest.json").read_bytes()),
                             self.manifests[version])
            profile = json.loads(checkout.profile.read_bytes())
            self.assertEqual(profile["shared_executor"]["python"], str(executor))
            journal = json.loads((checkout.profile.parent / "state.json").read_bytes())
            self.assertNotIn("release_change", journal)
            self.assertIn("profile", journal["items"])
            for row in journal["items"].values():
                self.assertEqual((row["version"], row["phase"]), (version, "installed"))
        self.assertEqual(len(homes), 2)
        return self.identities(retained)

    def identities(self, retained):
        result = {}
        for path in retained:
            record = entry.obtain.read(path)
            self.assertIsNotNone(record, path)
            result[path] = record.identity(), record.stamp
        return result

    def pending(self, result):
        self.assertEqual(result["status"], "partial", result)
        self.assertCountEqual([row["name"] for row in result["projects"]], [r.name for r in self.selected])
        missing = {}
        for row in result["projects"]:
            self.assertEqual(row["status"], "pending", row)
            self.assertGreater(row["missing_observations"], 0)
            missing[row["name"]] = row["missing_observations"]
        return missing

    def test_one_approved_group_preserves_both_pins_and_the_inactive_neighbor(self):
        self.transfer()

    def test_strict_resume_after_removing_a_peer_from_the_pair(self):
        self.transfer("peer-removed")

    def test_resume_after_common_publication_before_group_receipt(self):
        self.transfer("before-receipt")

    def test_resume_after_group_receipt_before_native_cleanup(self):
        self.transfer("receipt-saved")

    def receipt(self, plan_id, *, verified):
        operation = self.home / ".local/state/graphvon/manage" / plan_id
        path, = operation.glob("pair-*.json")
        value = json.loads(path.read_bytes())
        self.assertEqual((value["plan_id"], value["writer"]), (plan_id, self.primary.name))
        self.assertEqual(value["state"], "verified" if verified else "reserved")
        self.assertTrue(value["ticket"])
        if verified:
            self.assertCountEqual(value["profiles"], [root.name for root in self.selected])
        else:
            self.assertTrue(value["binding"])
            self.assertNotIn("profiles", value)
        return path

    def interrupt(self, plan_id, point):
        peer = self.selected[1]
        child = f"owner={str(self.primary)!r}\npeer={str(peer)!r}\npoint={point!r}\n" + INTERRUPT
        driver = ("from graphvon import manage, manage_transfer as transfer\n"
                  f"transfer._WORKER = {child!r} + transfer._WORKER\n"
                  "raise SystemExit(manage.main())")
        stopped = self.command(self.caller, "-IB", "-c", driver, "apply", plan_id, "--coordinated",
                               program=self.operator.with_name("python"), status=1)
        self.assertEqual((self.base / "interrupted").read_text(), point)
        self.assertNotEqual(json.loads(stopped.stdout)["status"], "complete")
        receipt = self.receipt(plan_id, verified=point == "receipt-saved")
        for root in self.selected:
            initial = self.storage / entry.obtain._scope(entry.obtain.Checkout.discover(root))
            selection = entry.obtain._Choice.load(initial)
            pin = entry.obtain._record(selection.home(selection.active), "pin.json")
            if root == self.primary:
                self.assertTrue(initial.with_suffix(".upgrade").is_file())
                self.assertEqual(pin["release"], self.expected[TARGET])
            elif point != "receipt-saved":
                self.assertEqual(pin["release"], self.expected[SOURCE])
        common = self.locations[self.primary]
        pair = json.loads((common / "graphvon-shared/pair/state.json").read_bytes())["items"]
        detached = point == "peer-removed"
        for event in entry.obtain.EVENTS:
            self.assertEqual(pair[event]["version"], SOURCE if detached else TARGET)
            self.assertEqual(len(pair[event]["dependencies"]), 2 if detached else 4)
        if detached:
            return {}
        published = [common / "hooks" / event for event in entry.obtain.EVENTS]
        if point == "receipt-saved":
            published.append(receipt)
        return self.identities(published)

    def transfer(self, point=None):
        source, old = self.executor(SOURCE)
        target, new = self.executor(TARGET)
        self.operator = new.with_name("graphvon-obtain")
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.primary, peer, self.inactive = (self.base / name for name in ("accounts", "reports", "inactive"))
        self.selected = (self.primary, peer)
        self.git(self.base, "init", "--quiet", "--template=", str(self.primary))
        for root in (peer, self.inactive):
            self.git(self.primary, "worktree", "add", "--orphan", "--quiet", str(root))
        self.locations = {r: Path(self.git(r, "rev-parse", "--absolute-git-dir").stdout.strip())
                          for r in (*self.selected, self.inactive)}
        (self.inactive / "keep.txt").write_text("Unselected project\n")
        requirements = self.base / "requirements.json"
        requirements.write_text(json.dumps(dict(version=1, roles=["cli", "method", *entry.obtain.EVENTS], cases=[])))
        settings = self.base / "inventory.json"
        settings.write_text(json.dumps(dict(version=1, settings={"user": str(self.home / ".codex/hooks.json")},
                                            reviewed=[])))
        for root in self.selected:
            installed = self.command(root, "--stable", SOURCE, "--git", "--record", source,
                                     "--offline", self.supply, "--shared-python", old, "--shared-owner",
                                     "--coordinated", "--apply", status=1, reply="apply\n")
            self.assertIn("Missing from the staged", installed.stderr)
            self.git(root, "add", "--", ".graphvon")
            registration = self.manage("register", root.name, "--group", "pair", "--allow", "status",
                                       "--allow", "update", "--allow", "shared", "--channel", "stable",
                                       "--requirements", requirements, "--codex-settings", settings,
                                       "--shared-python", old, "--shared-bundle", old.parents[2] / "bundle",
                                       "--target-shared-python", new, root=root)
            self.assertEqual(registration["status"], "registered")
        self.verify(SOURCE, old)
        preserved = self.retained()
        options = ("--stable", TARGET, "--record", target, "--offline", self.supply)
        if point is None:
            single = self.manage("plan", "--name", self.primary.name, *options, status=1)
            self.assertEqual(single["status"], "held", single)
        elif point == "peer-removed":
            options += ("--strict",)
        plan = self.manage("plan", "--group", "pair", *options)
        self.assertEqual(plan["status"], "ready", plan)
        names = [r.name for r in self.selected]
        self.assertCountEqual([p["name"] for p in plan["projects"]], names)
        for project in plan["projects"]:
            self.assertEqual(project["status"], "ready")
            self.assertCountEqual(project["shared"], names)
        self.verify(SOURCE, old)
        self.assertEqual(self.retained(), preserved)

        published = {}
        if point is None:
            result = self.manage("apply", plan["plan_id"], "--coordinated", status=1)
        else:
            published = self.interrupt(plan["plan_id"], point)
            self.assertEqual(self.retained(), preserved)
            result = self.manage("resume", plan["plan_id"], "--coordinated", status=1)
        missing = self.pending(result)
        active = self.verify(TARGET, new, plan["plan_id"])
        for path, prior in published.items():
            self.assertEqual(active[path], prior, path)
        self.assertEqual(self.manage("show", plan["plan_id"]), result)
        resumed = self.manage("resume", plan["plan_id"], "--coordinated", status=1)
        self.assertEqual(self.pending(resumed), missing)
        self.assertEqual(self.verify(TARGET, new, plan["plan_id"]), active)
        message = self.base / "message"
        message.write_text("Check both local selections\n")
        for root in (*self.selected, self.inactive):
            expected = "inactive" if root == self.inactive else "passed"
            for event in entry.obtain.EVENTS:
                args = ("--", str(message)) if event == "commit-msg" else ()
                check = self.git(root, "hook", "run", event, *args)
                self.assertIn(f"{event}: {expected}", check.stderr)
        self.assertEqual(self.retained(), preserved)
        self.assertFalse((self.locations[self.inactive] / "graphvon/adoption/profile.json").exists())


if __name__ == "__main__":
    unittest.main()
