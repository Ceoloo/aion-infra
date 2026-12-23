import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("checker", Path(__file__).with_name("check-agent-staging-evidence.py"))
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class EvidenceTests(unittest.TestCase):
    def valid(self):
        return {"environment":"staging","production_authorized":False,
                "runtime_digest":"sha256:"+"a"*64,"rollback_digest":"sha256:"+"b"*64,
                **{key:"c"*40 for key in ("runtime_commit","core_commit","data_commit","agent_os_commit")},
                "gates":{key:{"status":"pass","evidence_ref":"synthetic-test"} for key in checker.REQUIRED}}

    def test_complete_shape(self):
        self.assertEqual(checker.validate(self.valid()), [])

    def test_production_not_allowed(self):
        bundle = self.valid()
        bundle["production_authorized"] = True
        self.assertTrue(checker.validate(bundle))

    def test_missing_gate_and_mutable_tag(self):
        bundle = self.valid()
        del bundle["gates"]["reconciliation"]
        bundle["runtime_digest"] = "latest"
        self.assertEqual(len(checker.validate(bundle)), 2)
