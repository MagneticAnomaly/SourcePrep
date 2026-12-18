"""How the Python license gate treats a package that publishes no license.

``tools/check_python_licenses.py`` fails a package whose installed metadata
declares no license, unless the package has a recorded metadata exception.
GitHub's runner ships setuptools 79.0.1, a release that declares none, so the
gate failed there while it passed on a machine with a newer setuptools. These
tests hand the gate the row pip-licenses produces for such a release, so they
do not depend on which setuptools is installed.
"""
from __future__ import annotations

import pytest

from tools import check_python_licenses as gate


@pytest.fixture
def no_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every package look like one whose metadata declares no license."""
    monkeypatch.setattr(gate, "metadata_license", lambda name: "")


def _row(name: str, license_: str = "UNKNOWN") -> dict:
    return {"Name": name, "License": license_, "URL": f"https://example.invalid/{name}"}


def test_package_with_no_license_fails(no_metadata: None) -> None:
    offenders, applied = gate.check([_row("some-unlicensed-package")], strict_lgpl=False)
    assert len(offenders) == 1 and "some-unlicensed-package" in offenders[0]
    assert applied == []


@pytest.mark.parametrize("name", ["setuptools", "tokenizers"])
def test_recorded_metadata_gap_passes_and_is_reported(no_metadata: None, name: str) -> None:
    offenders, applied = gate.check([_row(name)], strict_lgpl=False)
    assert offenders == []
    assert len(applied) == 1 and name in applied[0] and "EXCEPTION" in applied[0]


def test_license_expression_is_used_when_pip_licenses_reports_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(gate, "metadata_license", lambda name: "MIT")
    offenders, applied = gate.check([_row("some-package")], strict_lgpl=False)
    assert offenders == [] and applied == []


def test_metadata_exception_does_not_cover_a_declared_gpl_license(no_metadata: None) -> None:
    # A metadata exception stands in for a missing license only. If the package
    # ever declared a forbidden one, the gate must still fail it.
    offenders, applied = gate.check([_row("setuptools", "GPL-3.0-only")], strict_lgpl=False)
    assert len(offenders) == 1 and "setuptools" in offenders[0]
    assert applied == []
