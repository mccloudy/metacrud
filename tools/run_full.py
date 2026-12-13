# Copyright 2026 John A. McCloud
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Run every test and fail when a check did not run.

A development tool, not part of the application. The full workflow on
GitHub's machines installs every package and program the tests look for,
so there a skipped test, or a program the tests pass over without a word,
is a check that never ran. Either fails the run unless it is allowed for
that system below.

    python tools/run_full.py

Prints each skip and each missing program or module, then the totals.
Exit status 0 when every test passed and nothing was left out, 1 otherwise.
"""

import importlib.util
import os
import shutil
import sys
import unittest
from typing import Dict, List, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, "tests")

# The skips each system may have, by the reason the test gives, and why.
ALLOWED_SKIPS: Dict[str, Dict[str, str]] = {
    "linux": {
        "needs Windows": "reads the properties Windows itself shows",
        "the MDX compiler check is not written yet": "a placeholder",
    },
    "windows": {
        "no POSIX shell": "the Linux installer is a POSIX shell script",
        "bash not available": "bash completion is run on POSIX systems only",
        "zsh not available": "zsh completion is run on POSIX systems only",
        "groff not available": "the manual pages are for Linux",
        "lexgrog not available": "the manual pages are for Linux",
        "the system file is under PROGRAMDATA on Windows": "checks the Linux path",
        "the MDX compiler check is not written yet": "a placeholder",
    },
}

# Programs some tests use when they are found and pass over silently when
# they are not: the sample programs are run by whichever interpreters and
# compilers there are, and the installer test asks man only when it is there.
REQUIRED_PROGRAMS: Dict[str, Tuple[str, ...]] = {
    "linux": ("sh", "node", "php", "ruby", "perl", "make", "gcc", "rustc", "go",
              "javac", "java", "man"),
    "windows": ("sh", "node", "php", "ruby", "perl", "make", "gcc", "rustc", "go",
                "javac", "java"),
}

# Modules some tests use the same way.
REQUIRED_MODULES = ("openpyxl", "yaml", "pyarrow", "tomllib")


def system_name() -> str:
    """The key of this system in the tables above."""
    if sys.platform.startswith("linux"):
        return "linux"
    if sys.platform == "win32":
        return "windows"
    raise SystemExit("run_full: no full run on %s" % sys.platform)


def missing(system: str) -> List[str]:
    """The required programs and modules that are not here, as report lines."""
    programs = ["missing program: " + name for name in REQUIRED_PROGRAMS[system]
                if not shutil.which(name)]
    modules = ["missing module: " + name for name in REQUIRED_MODULES
               if importlib.util.find_spec(name) is None]
    return programs + modules


def run_tests() -> unittest.TestResult:
    """Run the suite as `python -m unittest discover -s tests -v` does."""
    suite = unittest.defaultTestLoader.discover(TESTS)
    return unittest.TextTestRunner(verbosity=2).run(suite)


def skip_lines(skipped: List[Tuple[unittest.TestCase, str]], allowed: Dict[str, str]) -> List[str]:
    """One report line for each skip, saying whether it is allowed here."""
    return ["%s: %s: %s" % ("allowed" if reason in allowed else "not allowed", test.id(), reason)
            for test, reason in skipped]


def main() -> int:
    """Run the suite, print the report, and return the exit status."""
    system = system_name()
    absent = missing(system)
    result = run_tests()
    allowed = ALLOWED_SKIPS[system]
    refused = [reason for _, reason in result.skipped if reason not in allowed]
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    print()
    for line in skip_lines(result.skipped, allowed) + absent:
        print(line)
    print("%d tests on %s: %d failed, %d skipped (%d not allowed), %d missing"
          % (result.testsRun, system, failed, len(result.skipped), len(refused), len(absent)))
    return 1 if failed or refused or absent else 0


if __name__ == "__main__":
    sys.exit(main())
