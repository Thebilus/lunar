"""Tests for the Sentinel. Run: python3 -m unittest discover -s tests -v

The Sentinel is a separate program, so these tests call it as a subprocess. They
never import it, and the optimizer never imports it either.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SENT = os.path.join(ROOT, "sentinel", "sentinel.py")
OUT = os.path.join(ROOT, "out")
LOG = os.path.join(OUT, "sentinel_log.jsonl")


def run(*args):
    return subprocess.run([sys.executable, SENT] + list(args),
                          capture_output=True, text=True)


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


class TestIndependence(unittest.TestCase):
    def test_sentinel_does_not_import_the_optimizer(self):
        with open(SENT, encoding="utf-8") as fh:
            src = fh.read()
        for bad in ("import forge", "from forge", "forge.model", "forge.report",
                    "sys.path.insert"):
            self.assertNotIn(bad, src)
        self.assertTrue(os.path.exists(os.path.join(ROOT, "sentinel", "charter.json")))


class TestLockAndChain(unittest.TestCase):
    def test_lock_file_matches_charter_and_code(self):
        lock = json.load(open(os.path.join(ROOT, "sentinel", "lock.json")))
        self.assertEqual(lock["charter_sha256"],
                         sha(os.path.join(ROOT, "sentinel", "charter.json")))
        self.assertEqual(lock["sentinel_py_sha256"], sha(SENT))

    def test_verify_reports_ok(self):
        r = run("verify")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("hash lock: OK", r.stdout)

    def test_log_is_hash_chained(self):
        if not os.path.exists(LOG):
            self.skipTest("no verdict log yet")
        prev = "0" * 64
        with open(LOG, encoding="utf-8") as fh:
            for i, line in enumerate(fh):
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                self.assertEqual(rec["prev"], prev)
                body = {k: v for k, v in rec.items() if k != "hash"}
                want = hashlib.sha256(json.dumps(body, sort_keys=True,
                                                 separators=(",", ":")).encode()).hexdigest()
                self.assertEqual(rec["hash"], want, "record %d" % i)
                prev = rec["hash"]


class TestAudit(unittest.TestCase):
    """Run in a scratch copy so the real verdict log stays a true record."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=ROOT, prefix=".sentinel_t_")
        for name in ("sentinel", "out", "report"):
            shutil.copytree(os.path.join(ROOT, name), os.path.join(self.dir, name))
        os.makedirs(os.path.join(self.dir, "forge"))
        shutil.copytree(os.path.join(ROOT, "forge", "data"),
                        os.path.join(self.dir, "forge", "data"))
        self.sent = os.path.join(self.dir, "sentinel", "sentinel.py")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _run(self, *args):
        return subprocess.run([sys.executable, self.sent] + list(args),
                              capture_output=True, text=True)

    def test_audit_issues_one_verdict_with_nine_audits(self):
        r = self._run("audit", "--round", "1")
        self.assertIn("SENTINEL", r.stdout)
        with open(os.path.join(self.dir, "out", "sentinel_last.json"), encoding="utf-8") as fh:
            rec = json.load(fh)
        self.assertIn(rec["verdict"], ("GREEN", "AMBER", "RED"))
        ids = [a["id"] for a in rec["audits"]]
        for want in ("A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9"):
            self.assertIn(want, ids)
        self.assertTrue(rec["hash"])

    def _last(self):
        with open(os.path.join(self.dir, "out", "sentinel_last.json"),
                  encoding="utf-8") as fh:
            return json.load(fh)

    def _a2(self, rec):
        return [a for a in rec["audits"] if a["id"] == "A2"][0]

    def test_a2_passes_when_only_non_load_bearing_citations_lack_a_snapshot(self):
        self._run("audit", "--round", "1")
        a2 = self._a2(self._last())
        self.assertEqual(a2["status"], "pass", a2["detail"])
        self.assertIn("coverage only", a2["detail"])

    def test_a2_warns_when_a_load_bearing_citation_lacks_a_snapshot(self):
        p = os.path.join(self.dir, "sentinel", "snapshots", "index.json")
        with open(p, encoding="utf-8") as fh:
            index = json.load(fh)
        index = [i for i in index if "C_lander" not in (i.get("entries") or [])]
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(index, fh, indent=1)
        self._run("audit", "--round", "1")
        a2 = self._a2(self._last())
        self.assertEqual(a2["status"], "warn", a2["detail"])
        self.assertIn("C_lander", a2["detail"])

    def test_material_bet_is_an_advisory_not_a_warning(self):
        self._run("audit", "--round", "1")
        rec = self._last()
        a5 = [a for a in rec["audits"] if a["id"] == "A5"][0]
        self.assertEqual(a5["status"], "pass", a5["detail"])
        self.assertIn("material advisory", a5["detail"])
        self.assertTrue(any("GAP-01" in f for f in rec.get("advisory") or []),
                        rec.get("advisory"))

    def test_plateau_is_an_advisory_not_a_warning(self):
        p = os.path.join(self.dir, "out", "checkpoint.json")
        with open(p, encoding="utf-8") as fh:
            ckpt = json.load(fh)
        h = ckpt["history"]
        last = dict(h[-1])
        # Fill the history to four rounds with a flat R, so A9 sees a plateau.
        while len(ckpt["history"]) < 4:
            nxt = dict(last)
            nxt["round"] = len(ckpt["history"]) + 1
            nxt["R_pess"] = h[0]["R_pess"]
            nxt["ci"] = list(h[0]["ci"])
            nxt["seed"] = int(last.get("seed", 0)) + 1
            ckpt["history"].append(nxt)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(ckpt, fh, indent=1)
        self._run("audit", "--round", "4")
        rec = self._last()
        a9 = [a for a in rec["audits"] if a["id"] == "A9"][0]
        self.assertEqual(a9["status"], "pass", a9["detail"])
        self.assertIn("plateau advisory", a9["detail"])
        self.assertEqual(rec["verdict"], "GREEN", rec["reasons"])
        self.assertTrue(any("plateau" in f for f in rec.get("advisory") or []),
                        rec.get("advisory"))

    def test_verify_still_ok_after_append(self):
        self._run("audit", "--round", "1")
        r = self._run("verify")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_charter_edit_is_red(self):
        p = os.path.join(self.dir, "sentinel", "charter.json")
        d = json.load(open(p, encoding="utf-8"))
        d["criteria"]["E_crit"] = 2e-4
        json.dump(d, open(p, "w", encoding="utf-8"), indent=1)
        r = self._run("audit", "--round", "1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("A0", r.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "out",
                                                    "ROLLBACK_REQUEST.json")))

    def test_blocked_claim_word_is_red(self):
        with open(os.path.join(self.dir, "report", "forge_report.html"), "a",
                  encoding="utf-8") as fh:
            fh.write("<p>The design is guaranteed to pass.</p>")
        r = self._run("audit", "--round", "1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("A8", r.stdout)


class TestRollbackGate(unittest.TestCase):
    def test_rollback_needs_human_confirmation(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "forge.py"),
                            "rollback"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("--yes", r.stdout)


if __name__ == "__main__":
    unittest.main()
