#!/usr/bin/env python3
"""Check that the tests mirror the marimo notebooks 1:1 (repo-local layout gate).

Why this exists (and why it is *not* the bundled Rhiza checker)
---------------------------------------------------------------
Rhiza ships a ``check_test_layout.py`` that assumes a ``src/<pkg>`` source tree.
This project has no ``src/``: its "source" is the set of marimo notebooks under
``book/marimo/notebooks`` plus the plain helper modules under ``book/marimo/helpers``,
and ``tests/`` mirrors *those*. Pointed at the default
``src/`` the bundled checker reports every test as an orphan even though real 1:1
parity is intact, so this repo ships its own gate that understands the actual
layout:

  * every module ``book/marimo/{notebooks,helpers}/<Name>.py`` has a mirror test
    ``tests/test_<name>.py`` — matched case-insensitively, because the notebooks
    are TitleCased (``Experiment1.py`` <-> ``test_experiment1.py``);
  * every ``tests/test_*.py`` maps back to a notebook module, except the declared
    cross-cutting integration tests in ``INTEGRATION_TESTS`` and the tests that
    flow down from the template in ``TEMPLATE_TESTS``.

``test_notebook_sharpe.py`` is such an integration test: it executes *all* the
experiment notebooks end-to-end and asserts their Sharpe ratios, so it has no
single source module and is allow-listed rather than treated as an orphan.
``test_rhiza_packaging.py`` and ``test_rhiza_imports.py`` are template tests:
they arrive via the rhiza SYNC action and check the declared-vs-installed package
version and that every package module imports on a bare install, so they mirror
no notebook of this project either.

Unlike the bundled checker this gate is deliberately file-level only. The project
exercises its classes (e.g. ``optimize.Experiment``) through plain pytest
functions rather than mirrored ``Test*`` classes, which is idiomatic pytest and
intentionally left unconstrained here.

Run it directly or via the ``check-test-layout`` pre-commit hook::

    python3 scripts/check_test_layout.py

Uses only the standard library, matching the other scripts in this folder.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK_DIR = ROOT / "book" / "marimo" / "notebooks"
# The plain (non-marimo) modules -- ``optimize.py`` and ``preamble.py``. They live
# outside NOTEBOOK_DIR because the book build exports everything there with marimo,
# but they are source all the same and need their mirror tests.
HELPERS_DIR = ROOT / "book" / "marimo" / "helpers"
TESTS_DIR = ROOT / "tests"

# Test files that legitimately have no single source module: cross-cutting
# tests that drive several source modules at once. ``test_notebook_sharpe.py``
# executes every experiment notebook end-to-end; ``test_doctests.py`` runs the
# doctest examples of every hand-written module.
INTEGRATION_TESTS = {"test_notebook_sharpe.py", "test_doctests.py"}

# Test files that flow down from the rhiza template (SYNC action) and therefore
# mirror no notebook of this project.
TEMPLATE_TESTS = {"test_rhiza_packaging.py", "test_rhiza_imports.py"}

# Tests for this folder's own gate scripts. They mirror ``scripts/<name>.py``
# rather than a notebook, so the reverse check below would otherwise report them
# as orphans — which is what kept these two scripts untested (issue #516): the
# layout gate structurally forbade its own test. Kept as an explicit named set
# rather than a blanket "anything matching a scripts/ module" rule, so adding a
# script still requires a deliberate decision about whether it needs a test.
SCRIPT_TESTS = {"test_check_test_layout.py", "test_check_inline_pins.py"}

_EXEMPT = INTEGRATION_TESTS | TEMPLATE_TESTS | SCRIPT_TESTS

# Non-test helper modules under tests/ (imported by the tests, not test files
# themselves). ``test_*.py`` globbing already excludes these; listed for clarity.
_IGNORED = {"__init__.py", "conftest.py"}


def _notebook_modules() -> dict[str, Path]:
    """Return ``{lowercased stem: path}`` for every notebook and helper module (flat layout).

    Stems are lowercased because the notebooks are TitleCased while their mirror
    tests are not (``Experiment1.py`` <-> ``test_experiment1.py``):

        >>> sorted(_notebook_modules())
        ['experiment1', 'experiment2', 'experiment3', 'experiment4', 'experiment5', 'optimize', 'preamble']
    """
    modules = sorted([*NOTEBOOK_DIR.glob("*.py"), *HELPERS_DIR.glob("*.py")])
    return {path.stem.lower(): path for path in modules if path.name not in _IGNORED}


def _test_files() -> list[Path]:
    """Return the ``test_*.py`` files under ``tests/`` (ignoring conftest)."""
    return sorted(path for path in TESTS_DIR.glob("test_*.py") if path.name not in _IGNORED)


def _missing_mirror_tests(notebooks: dict[str, Path]) -> list[str]:
    """Forward check: every notebook module needs a mirror ``test_<name>.py``.

    Passing a notebook that has no mirror shows the name this gate derives for the
    test it wanted. The trailing notebook path is omitted from the example because
    ``Path`` renders it with the platform separator, and this suite runs on Windows
    too — the unit tests in ``tests/test_check_test_layout.py`` match on substrings
    for the same reason:

        >>> errors = _missing_mirror_tests({"nosuch": NOTEBOOK_DIR / "NoSuch.py"})
        >>> errors[0].startswith("missing test file tests/test_nosuch.py for notebook")
        True
    """
    return [
        f"missing test file tests/test_{stem}.py for notebook {module.relative_to(ROOT)}"
        for stem, module in notebooks.items()
        if not (TESTS_DIR / f"test_{stem}.py").exists()
    ]


def _orphan_test_files(notebooks: dict[str, Path]) -> list[str]:
    """Reverse check: every test file maps to a notebook module or an integration test."""
    orphans = []
    for test_file in _test_files():
        stem = test_file.stem[len("test_") :]
        if test_file.name not in _EXEMPT and stem not in notebooks:
            orphans.append(
                f"orphan test file {test_file.relative_to(ROOT)} "
                f"(no module {stem}.py in {NOTEBOOK_DIR.relative_to(ROOT)} or {HELPERS_DIR.relative_to(ROOT)}, "
                f"and not listed in INTEGRATION_TESTS or TEMPLATE_TESTS)"
            )
    return orphans


def check() -> list[str]:
    """Return a list of layout violations (empty when the layout is clean).

    Run against this repository it is the gate's own passing verdict, so the
    example below fails the moment the layout stops mirroring:

        >>> check()
        []
    """
    notebooks = _notebook_modules()
    return _missing_mirror_tests(notebooks) + _orphan_test_files(notebooks)


def main() -> int:
    """Check the notebook/test layout and return an exit code."""
    errors = check()
    if errors:
        print("Test-layout check failed:", file=sys.stderr)
        for err in errors:
            print(f"  ✗ {err}", file=sys.stderr)
        return 1
    print("Test layout OK: tests mirror the marimo notebooks 1:1")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
