"""Self-test of ci_cve.py; the `cve` job runs it right before the check itself."""

import unittest

import ci_cve

SHA = "a" * 40


def dep(name, ref=SHA):
    return {"name": name, "ref": ref}


def osv(known):
    """A fake OSV: commit -> ids. The control commits answer unless overridden."""
    answers = {commit: [vuln] for commit, vuln in ci_cve.CONTROLS.values()} | known
    return lambda commit: answers.get(commit, [])


class Audit(unittest.TestCase):
    def test_clean_pin_passes(self):
        self.assertEqual(ci_cve.audit([dep("spdlog"), dep("sep")], osv({})), [])

    def test_vulnerable_pin_fails(self):
        problems = ci_cve.audit([dep("cfitsio")], osv({SHA: ["CVE-1"]}))
        self.assertEqual(len(problems), 1)
        self.assertIn("CVE-1", problems[0])

    def test_source_that_stopped_answering_fails(self):
        self.assertTrue(ci_cve.audit([dep("spdlog")], lambda commit: []))

    def test_dependency_nobody_classified_fails(self):
        self.assertTrue(ci_cve.audit([dep("spdlog"), dep("newlib")], osv({})))

    def test_pin_that_is_not_a_commit_fails(self):
        self.assertTrue(ci_cve.audit([dep("spdlog", "v1.14.1")], osv({})))

    def test_nothing_audited_fails(self):
        self.assertTrue(ci_cve.audit([], osv({})))
        self.assertTrue(ci_cve.audit([dep("sep")], osv({})))


if __name__ == "__main__":
    unittest.main()
