# Releasing

The steps of a release, for whoever makes one. A person starts each of them
and approves the upload; nothing is published by a push or a tag.

The package is built and uploaded by GitHub's machine
(`.github/workflows/publish.yml`), not from anyone's computer: a package is
published for good, and one built on a person's machine can carry that
machine's details (a source package records who owned each file, for one).
No token is kept anywhere.

## Once

- An account on [PyPI](https://pypi.org/) and one on
  [TestPyPI](https://test.pypi.org/).
- On each, a trusted publisher for the project `metacrud` (Publishing, in
  the account's or the project's settings; "pending publisher" before the
  first upload): owner `mccloudy`, repository `metacrud`, workflow
  `publish.yml`, environment `testpypi` on TestPyPI and `pypi` on PyPI.
- In the repository's settings, the environments `testpypi` and `pypi`,
  each with a required reviewer, so an upload waits to be approved.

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
5. **Merge** to `main`.
6. **Try it from TestPyPI** first:

   ```
   gh workflow run publish.yml -f index=testpypi
   ```

   The first job builds `metacrud-VERSION.tar.gz` and
   `metacrud-VERSION-py3-none-any.whl`, checks them with `twine check` and
   with `tools/check_packages.py`, which fails the run when a package holds
   a file an editor left, an email address in its details, an owner other
   than root in the source package, or the name of the machine that built
   it. The run then waits. Download what it built and look through it:

   ```
   gh run download RUN --name packages --dir release
   python tools/check_packages.py release/*
   ```

   Approve the upload (the run's page, "Review deployments") only then.
   Afterwards:

   ```
   python -m venv try
   try/bin/pip install --pre --index-url https://test.pypi.org/simple/ metacrud
   try/bin/metacrud --version
   ```

7. **Upload:** `gh workflow run publish.yml -f index=pypi`, looked through
   and approved the same way.
8. **Tag** what was published: `git tag v0.1.0a1 && git push origin v0.1.0a1`.
9. **Afterwards**, set `__version__` to the next development version
   (`0.1.0a2.dev0`) so that builds from `main` are not taken for the release.

To build the packages on your own machine, to look at and not to upload:
`pyproject-build --outdir release`, the command of the `build` package
(`pip install build "setuptools>=77" twine`; setuptools 77 needs Python 3.9
or later, though the package itself installs on 3.8). Do not write
`python -m build` in the repository's root: there it runs the repository's
own `build.py`, which makes the single-file build instead. `dist/` is not
used for this: it holds the committed single-file build.

## To know before the first upload

- The name `metacrud` is claimed on PyPI by the first upload; until then
  anyone may take it.
- A version number can be uploaded once. A mistake needs a new number
  (`0.1.0a2`), which is what TestPyPI is for.
- The README is the project's page on PyPI, which does not resolve a link
  relative to the repository: every link in it is a full address, and a test
  keeps it so.
- The account that uploads is shown on the project's page as its maintainer.
- pip installs a pre-release without being asked while the project has no
  other kind of release. Once there is a full release, a pre-release is
  installed only with `--pre` or by its exact version.
