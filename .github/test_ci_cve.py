"""Self-test of ci_cve.py; the `cve` job runs it right before the check itself."""

import contextlib
import io
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

import ci_cve

ROOT = pathlib.Path(__file__).resolve().parent.parent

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


class Main(unittest.TestCase):
    """The whole check, with the real SBOM script reading a changed copy of the pins."""

    def run_with(self, change):
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
            for name in ("scripts/fetchcontent-sbom.py", "cmake/dependencies.cmake"):
                pathlib.Path(name).parent.mkdir()
                shutil.copy(ROOT / name, name)
            pins = pathlib.Path("cmake/dependencies.cmake")
            before = pins.read_text(encoding="utf-8")
            pins.write_text(change(before), encoding="utf-8")
            with mock.patch.object(ci_cve, "query_osv", osv({})), \
                    contextlib.redirect_stdout(io.StringIO()):
                return ci_cve.main()

    def test_pins_as_they_are_pass(self):
        self.assertEqual(self.run_with(lambda pins: pins), 0)

    def test_declaration_in_lower_case_fails(self):
        self.assertEqual(self.run_with(
            lambda pins: pins.replace("FetchContent_Declare(", "fetchcontent_declare(", 1)), 1)

    def test_declaration_by_url_fails(self):
        self.assertEqual(self.run_with(lambda pins: pins + (
            "\nFetchContent_Declare(\n    zlib\n    URL https://example.org/zlib.tar.gz\n)\n")), 1)


if __name__ == "__main__":
    unittest.main()
