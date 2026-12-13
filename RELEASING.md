# Releasing

The steps of a release, for whoever makes one. Nothing here runs by itself:
no workflow uploads anything.

## Once

- An account on [PyPI](https://pypi.org/) and one on
  [TestPyPI](https://test.pypi.org/), each with an API token.
- The tools, in the development environment:
  `pip install build "setuptools>=77" twine`. Building needs Python 3.9 or
  later, because setuptools 77 does; the package itself installs on 3.8.

## For each release

1. **Version.** Set `__version__` in `metacrud/__init__.py` (`0.1.0a1` for the
   first alpha; see `VersionTests` for the allowed form).
2. **Changelog.** In `CHANGELOG.md`, give the version's heading its date in
   place of "not yet released", move what is under `Unreleased` beneath it,
   and leave `Unreleased` empty.
3. **Rebuild** the single-file build and the manual pages, which carry the
   version: `python build.py`.
4. **Test.** `pytest` and `python -m unittest discover -s tests`; then the
   full run on GitHub's machines: `gh workflow run full.yml --ref BRANCH`.
5. **Merge** to `main`, and tag it: `git tag v0.1.0a1 && git push origin
   v0.1.0a1`.
6. **Build the package** from a clean checkout of the tag:

   ```
   pyproject-build --outdir release
   python -m twine check release/*
   ```

   `pyproject-build` is the command of the `build` package. Do not write
   `python -m build` in the repository's root: there it runs the
   repository's own `build.py`, which makes the single-file build instead.

   `release/` then holds `metacrud-VERSION.tar.gz` and
   `metacrud-VERSION-py3-none-any.whl`. (`dist/` is not used for this: it
   holds the committed single-file build.)
7. **Try it from TestPyPI** first:

   ```
   python -m twine upload --repository testpypi release/*
   python -m venv try && try/bin/pip install --index-url https://test.pypi.org/simple/ metacrud
   try/bin/metacrud --version
   ```

8. **Upload:** `python -m twine upload release/*`.
9. **Afterwards**, set `__version__` to the next development version
   (`0.1.0a2.dev0`) so that builds from `main` are not taken for the release.

## To know before the first upload

- The name `metacrud` is claimed on PyPI by the first upload; until then
  anyone may take it.
- A version number can be uploaded once. A mistake needs a new number
  (`0.1.0a2`), which is what TestPyPI is for.
- The README is the project's page on PyPI. Its links to other files of the
  repository (`docs/site/...`, `metacrud/help/guide.md`) are relative, which
  PyPI does not resolve; they need full addresses once the repository is
  public.
- pip installs a pre-release only when asked: `pip install --pre metacrud`,
  or the exact version.
