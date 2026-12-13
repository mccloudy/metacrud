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

Each failure is printed as it happens, so that it is in the log even if
the run is stopped later. A test that takes longer than TEST_LIMIT seconds
stops the run, with the stack of every thread printed, instead of holding
the machine until the job's own time runs out. At the end come the failed
tests, each skip and each missing program or module, then the totals.
Exit status 0 when every test passed and nothing was left out, 1 otherwise.
"""

import faulthandler
import importlib.util
import os
import shutil
import sys
import unittest
from types import TracebackType
from typing import Dict, List, Optional, Tuple, Type

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, "tests")
# Seconds one test may take. The slowest, which have LibreOffice convert
# several files, take well under a minute.
TEST_LIMIT = 600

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
        "ogginfo not installed": "vorbis-tools has no Windows build",
        "vorbiscomment not installed": "vorbis-tools has no Windows build",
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

# What unittest is given about an exception: sys.exc_info()'s three parts.
ErrorInfo = Tuple[Type[BaseException], BaseException, TracebackType]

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


class WatchedResult(unittest.TextTestResult):
    """A test result that prints each failure as it happens and stops the
    run when one test takes longer than TEST_LIMIT seconds."""

    def startTest(self, test: unittest.TestCase) -> None:
        faulthandler.dump_traceback_later(TEST_LIMIT, exit=True)
        super().startTest(test)

    def stopTest(self, test: unittest.TestCase) -> None:
        faulthandler.cancel_dump_traceback_later()
        super().stopTest(test)

    def addError(self, test: unittest.TestCase, err: ErrorInfo) -> None:
        super().addError(test, err)
        self.stream.writeln(self.errors[-1][1])

    def addFailure(self, test: unittest.TestCase, err: ErrorInfo) -> None:
        super().addFailure(test, err)
        self.stream.writeln(self.failures[-1][1])

    def addSubTest(self, test: unittest.TestCase, subtest: unittest.TestCase,
                   err: Optional[ErrorInfo]) -> None:
        super().addSubTest(test, subtest, err)
        if err is not None:
            failed = self.failures if issubclass(err[0], test.failureException) else self.errors
            self.stream.writeln(failed[-1][1])

    def printErrorList(self, flavour: str, errors: List[Tuple[unittest.TestCase, str]]) -> None:
        """Nothing: each failure was printed when it happened."""


def run_tests() -> unittest.TestResult:
    """Run the suite as `python -m unittest discover -s tests -v` does."""
    suite = unittest.defaultTestLoader.discover(TESTS)
    return unittest.TextTestRunner(verbosity=2, resultclass=WatchedResult).run(suite)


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
    failed = ["failed: " + test.id() for test, _ in result.failures + result.errors]
    failed += ["unexpected success: " + test.id() for test in result.unexpectedSuccesses]
    print()
    for line in failed + skip_lines(result.skipped, allowed) + absent:
        print(line)
    print("%d tests on %s: %d failed, %d skipped (%d not allowed), %d missing"
          % (result.testsRun, system, len(failed), len(result.skipped), len(refused), len(absent)))
    return 1 if failed or refused or absent else 0


if __name__ == "__main__":
    sys.exit(main())
