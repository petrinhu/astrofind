"""Known vulnerabilities in the libraries that CMake compiles into AstroFind.

The pins of cmake/dependencies.cmake are git commits, a format that pip-audit, grype and trivy do
not read. OSV (https://osv.dev) answers by commit. An empty answer may also mean that OSV does not
know the project, so each library has a control: a commit OSV must flag, or the check fails.
"""

import json
import pathlib
import re
import subprocess
import sys
import urllib.request

# library: (vulnerable commit, a vulnerability OSV lists for it)
CONTROLS = {
    "spdlog": ("f355b3d58f7067eee1706ff3c801c2361011f3d5", "CVE-2025-6140"),  # v1.15.1
    "nlohmann_json": ("a8a547d7a212a6a39943bbd5b4220be504a1a33e", "OSV-2022-409"),
    "cfitsio": ("d6d27653740864a0483e74cff23c53e34e1dceee", "CVE-2026-115504"),  # 4.7.0
}
# OSV has no record at all for these, so nothing here audits them. Printed on every run.
NOT_AUDITED = {
    "sep": "no record in OSV",
    "ccfits": "no record in OSV; source tarball in originals/",
    "catch2": "no record in OSV; tests only, never shipped",
    "Qt, FFTW, libarchive, LibRaw and the system cfitsio": "each distribution ships and patches them "
        "(the AppImage carries the ones of Debian 12)",
}


def audit(dependencies, query):
    """Problems found (empty: approved). `query(commit)` returns the ids OSV lists for it."""
    problems, audited = [], 0
    for name, ref in ((d["name"], d["ref"]) for d in dependencies):
        if name in NOT_AUDITED:
            continue
        if name not in CONTROLS:
            problems.append(f"{name}: new dependency; give it a control in ci_cve.py")
        elif not re.fullmatch(r"[0-9a-f]{40}", ref):
            problems.append(f"{name}: {ref} is not a commit, OSV cannot look it up")
        elif CONTROLS[name][1] not in query(CONTROLS[name][0]):
            problems.append(f"{name}: OSV no longer lists {CONTROLS[name][1]}; it is not auditing")
        else:
            audited += 1
            problems += [f"{name} at {ref}: https://osv.dev/vulnerability/{v}" for v in query(ref)]
    if not audited:
        problems.append("no dependency was audited")
    return problems


def unread(cmake, dependencies):
    """A declaration that fetchcontent-sbom.py skipped would leave the check green, unread."""
    declared = len(re.findall(r"(?im)^\s*FetchContent_Declare\s*\(", cmake))
    if declared == len(dependencies):
        return []
    return [f"cmake/dependencies.cmake declares {declared} libraries and "
            f"{len(dependencies)} were read; use FetchContent_Declare with GIT_REPOSITORY and GIT_TAG"]


def query_osv(commit):
    request = urllib.request.Request("https://api.osv.dev/v1/query",
                                     json.dumps({"commit": commit}).encode())
    with urllib.request.urlopen(request, timeout=60) as answer:
        return [v["id"] for v in json.load(answer).get("vulns", [])]


def main():
    sbom = json.loads(subprocess.run([sys.executable, "scripts/fetchcontent-sbom.py"],
                                     capture_output=True, check=True).stdout)
    dependencies = [{"name": c["name"], "ref": p["value"]} for c in sbom["components"]
                    for p in c["properties"] if p["name"] == "astrofind:git-ref"]
    for name, reason in NOT_AUDITED.items():
        print(f"NOT AUDITED: {name}: {reason}")
    for d in dependencies:
        print(f"{d['name']}: {d['ref']}")
    cmake = pathlib.Path("cmake/dependencies.cmake").read_text(encoding="utf-8")
    problems = unread(cmake, dependencies) + audit(dependencies, query_osv)
    print("\n".join(problems) or "no known vulnerability in the audited dependencies")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
