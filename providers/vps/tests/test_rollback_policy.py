"""Exercise deploy.sh's rollback path offline; no Docker daemon, network, or DB."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "deploy.sh"
IMAGE = "ghcr.io/ceoloo/aion-runtime@sha256:"
OLD, NEW, OTHER = [IMAGE + c * 64 for c in "abc"]
OLD_SHA = "d" * 40
KEY_PRIOR = "AION_ROLLBACK_COMPATIBLE_IMAGE"
KEY_SHA = "AION_ROLLBACK_COMPATIBLE_GIT_SHA"
KEY_NEW = "AION_ROLLBACK_TESTED_CANDIDATE_IMAGE"
POLICY = {KEY_PRIOR: OLD, KEY_SHA: OLD_SHA, KEY_NEW: NEW}

# Producers are mocked at the CLI boundary, not inside the deployment script.
DOCKER = """#!/bin/sh
set -eu
case "$1:$2" in
 network:inspect|compose:pull|compose:run|compose:--profile) exit 0 ;;
 compose:ps) echo fixture-cid ;;
 inspect:-f)
   case "$3" in
     *RepoDigests*) echo "$FIXTURE_OLD" ;;
     *Config.Env*) echo "GIT_SHA=$FIXTURE_SHA" ;;
     *Config.Image*) echo "$FIXTURE_OLD" ;;
     *State.Health.Status*) echo healthy ;;
     *Image*) echo fixture-id ;;
     *) exit 95 ;;
   esac ;;
 compose:up)
   if [ -n "${AION_IMAGE:-}" ]; then
     echo "$AION_IMAGE" >> "$ROLLS"
     [ "$RESTORE_OK" = yes ] || exit 1
   fi ;;
 compose:exec) exit 1 ;;  # candidate fails its post-readiness smoke test
 *) echo "unexpected docker invocation" >&2; exit 95 ;;
esac
"""


class RollbackTests(unittest.TestCase):
    def exercise(self, protected, restored=False, inherited=None, restore_ok=True):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            scripts = root / "scripts"
            scripts.mkdir()
            shutil.copyfile(SCRIPT, scripts / "deploy.sh")
            # The independent Compose preflight is outside this test's scope.
            validate = scripts / "validate-env.sh"
            validate.write_text("#!/bin/sh\nexit 0\n")
            validate.chmod(0o755)
            docker = bin_dir / "docker"
            docker.write_text(DOCKER)
            docker.chmod(0o755)
            values = {"MIGRATION_DATABASE_URL": "fixture", "AION_DOMAIN": "unit.invalid",
                      "AION_IMAGE": NEW, "GIT_SHA": "e" * 40,
                      "AION_SKIP_PUBLIC_PROBE": "1", **protected}
            dot_env = root / ".env"
            dot_env.write_text("".join(f"{k}={v}\n" for k, v in values.items()))
            rolls = root / "rolls"
            rolls.touch()
            env = {"PATH": str(bin_dir) + os.pathsep + os.defpath,
                   "AION_COMPOSE_DIR": str(root), "FIXTURE_OLD": OLD,
                   "FIXTURE_SHA": OLD_SHA, "ROLLS": str(rolls),
                   "RESTORE_OK": "yes" if restore_ok else "no", **(inherited or {})}
            run = subprocess.run(["bash", str(scripts / "deploy.sh")], env=env,
                                 capture_output=True, text=True, timeout=10)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("smoke test", run.stdout)
            self.assertEqual(rolls.read_text().splitlines(), [OLD] if restored else [])
            fields = dict(line.split("=", 1) for line in dot_env.read_text().splitlines())
            self.assertEqual(fields["AION_IMAGE"], OLD if restored else NEW)
            self.assertEqual(fields["GIT_SHA"], OLD_SHA if restored else "e" * 40)
            if restored and restore_ok:
                self.assertIn("restored a healthy previous revision", run.stderr)
            else:
                self.assertIn("MANUAL INTERVENTION REQUIRED", run.stderr)
                self.assertNotIn("restored a healthy previous revision", run.stderr)

    def test_exact_reviewed_transition(self):
        self.exercise(POLICY, restored=True)

    def test_prior_only_legacy_configuration(self):
        self.exercise({KEY_PRIOR: OLD, KEY_SHA: OLD_SHA})

    def test_different_candidate_from_same_prior(self):
        self.exercise({**POLICY, KEY_NEW: OTHER})

    def test_prior_mismatch(self):
        self.exercise({**POLICY, KEY_PRIOR: OTHER})

    def test_prior_commit_mismatch(self):
        self.exercise({**POLICY, KEY_SHA: "f" * 40})

    def test_no_qualification(self):
        self.exercise({})

    def test_environment_cannot_supply_missing_permission(self):
        self.exercise({}, inherited=POLICY)

    def test_failed_restore_not_reported_healthy(self):
        self.exercise(POLICY, restored=True, restore_ok=False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
