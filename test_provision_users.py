import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parent
EX = ROOT / "roster.json"


class ProvisionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.registry = self.root / "registry.json"

    def cli(self, action, *args, request=EX):
        return subprocess.run([sys.executable,str(ROOT/"provision_users.py"),action,"--request",
                               str(request),*map(str,args)],capture_output=True,text=True,timeout=10)

    def test_cli_plan_apply_and_repeat_checks(self):
        plan = self.cli("plan")
        self.assertEqual(plan.returncode,0,plan.stderr)
        self.assertEqual(json.loads(plan.stdout)["create_users"],["lab-alex","lab-reporter"])
        self.assertFalse(self.registry.exists())
        applied = self.cli("apply","--output",self.registry)
        self.assertEqual(applied.returncode,0,applied.stderr)
        state = json.loads(self.registry.read_text())
        self.assertEqual([item["uid"] for item in state["users"].values()],[2000,2001])
        self.assertEqual(state["users"]["lab-reporter"]["shell"],"/usr/sbin/nologin")
        repeat = json.loads(self.cli("plan","--state",self.registry).stdout)
        self.assertEqual(repeat["unchanged_users"],["lab-alex","lab-reporter"])
        self.assertEqual(repeat["create_groups"],[])

    def test_changed_user_blocks_output_and_preserves_registry(self):
        self.cli("apply","--output",self.registry)
        original = self.registry.read_bytes()
        requested = json.loads(EX.read_text())
        requested["users"]["lab-alex"]["shell"] = "/bin/sh"
        changed, output = self.root/"changed.json", self.root/"next.json"
        changed.write_text(json.dumps(requested))
        result = self.cli("apply","--state",self.registry,"--output",output,request=changed)
        self.assertEqual(result.returncode,1,result.stderr)
        self.assertFalse(output.exists())
        self.assertEqual(self.registry.read_bytes(),original)

    def test_output_never_overwritten_and_unknown_group_rejected(self):
        self.registry.write_text("preserve")
        self.assertEqual(self.cli("apply","--output",self.registry).returncode,2)
        self.assertEqual(self.registry.read_text(),"preserve")
        requested = json.loads(EX.read_text())
        requested["users"]["lab-alex"]["primary"] = "nonexistent"
        bad = self.root/"bad.json"
        bad.write_text(json.dumps(requested))
        self.assertEqual(self.cli("plan",request=bad).returncode,2)

    def test_unlisted_user_retained(self):
        self.cli("apply","--output",self.registry)
        requested = json.loads(EX.read_text())
        del requested["users"]["lab-reporter"]
        changed, output = self.root/"changed.json", self.root/"next.json"
        changed.write_text(json.dumps(requested))
        result = self.cli("apply","--state",self.registry,"--output",output,request=changed)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn("lab-reporter",json.loads(output.read_text())["users"])
