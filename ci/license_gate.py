"""Dependency license gate (docs/CODING_STANDARDS.md, section 4).

Reads the licenses of every installed dependency and fails when one is not on
the allowlist, including when the license is unknown. A package may be let
through only by an entry in ``.license-exceptions.json`` that names the
license and gives a reason.

Inputs:
    pip-licenses:    ``pip-licenses --format=json --with-system=false``
    license-checker: ``npx license-checker-rseidelsohn --json``

Usage::

    python -m ci.license_gate pip licenses.json
    python -m ci.license_gate npm licenses.json [more.json ...]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Final

ALLOWED: Final = frozenset(
    {
        "MIT",
        "MIT-0",
        "Apache-2.0",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "ISC",
        "0BSD",
        "PSF-2.0",
        "Python-2.0",
        "Unlicense",
        "CC0-1.0",
        "BlueOak-1.0.0",
        "MPL-2.0",
    }
)
# Classifier and free-text spellings that pip and npm report, mapped to SPDX.
ALIASES: Final = {
    "mit license": "MIT",
    "the mit license": "MIT",
    "apache software license": "Apache-2.0",
    "apache license 2.0": "Apache-2.0",
    "apache license, version 2.0": "Apache-2.0",
    "apache 2.0": "Apache-2.0",
    "apache-2": "Apache-2.0",
    "apache 2": "Apache-2.0",
    "bsd license": "BSD-3-Clause",
    "bsd": "BSD-3-Clause",
    "3-clause bsd license": "BSD-3-Clause",
    "new bsd license": "BSD-3-Clause",
    "simplified bsd": "BSD-2-Clause",
    "isc license": "ISC",
    "isc license (iscl)": "ISC",
    "python software foundation license": "PSF-2.0",
    "mozilla public license 2.0 (mpl 2.0)": "MPL-2.0",
    "the unlicense (unlicense)": "Unlicense",
    "cc0 1.0 universal (cc0 1.0) public domain dedication": "CC0-1.0",
    "blue oak model license 1.0.0": "BlueOak-1.0.0",
}
_SPLIT_OR: Final = re.compile(r"\s+OR\s+|\s*;\s*|\s*/\s*", re.IGNORECASE)
_SPLIT_AND: Final = re.compile(r"\s+AND\s+", re.IGNORECASE)


class LicenseError(Exception):
    """An input or exceptions file is malformed."""


def normalize(name: str) -> str:
    """Map one license name to its SPDX id, or return it unchanged."""
    cleaned = name.strip().strip("()").strip().rstrip("*")
    return ALIASES.get(cleaned.lower(), cleaned)


def allowed(expression: str) -> bool:
    """True when an SPDX-like expression is satisfiable with allowed licenses.

    ``A OR B`` needs one allowed side; ``A AND B`` needs both.
    """
    expression = expression.strip().strip("()")
    if not expression or expression.upper() in {"UNKNOWN", "UNLICENSED"}:
        return False
    options = _SPLIT_OR.split(expression)
    return any(
        all(normalize(part) in ALLOWED for part in _SPLIT_AND.split(option))
        for option in options
        if option.strip()
    )


def from_pip(data: object) -> dict[str, str]:
    """Read pip-licenses JSON into ``package -> license``."""
    if not isinstance(data, list):
        msg = "pip-licenses output must be a JSON list"
        raise LicenseError(msg)
    return {f"{row['Name']}@{row['Version']}": str(row["License"]) for row in data}


def from_npm(data: object) -> dict[str, str]:
    """Read license-checker JSON into ``package -> license``."""
    if not isinstance(data, dict):
        msg = "license-checker output must be a JSON object"
        raise LicenseError(msg)
    found: dict[str, str] = {}
    for package, info in data.items():
        licenses = info.get("licenses", "UNKNOWN") if isinstance(info, dict) else "UNKNOWN"
        found[package] = " OR ".join(licenses) if isinstance(licenses, list) else str(licenses)
    return found


def load_exceptions(path: Path) -> dict[str, str]:
    """Read ``package -> license`` exceptions; each must carry a reason."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        msg = f"{path}: expected an object"
        raise LicenseError(msg)
    result: dict[str, str] = {}
    for package, entry in data.items():
        if not isinstance(entry, dict) or not entry.get("reason") or not entry.get("license"):
            msg = f"{path}: {package} needs both 'license' and 'reason'"
            raise LicenseError(msg)
        result[package] = str(entry["license"])
    return result


def _name(package: str) -> str:
    return package.rsplit("@", 1)[0] if package.rfind("@") > 0 else package


def violations(packages: dict[str, str], exceptions: dict[str, str]) -> list[str]:
    """List packages whose license is neither allowed nor excepted."""
    bad = []
    for package, license_name in sorted(packages.items()):
        if allowed(license_name):
            continue
        excepted = exceptions.get(package) or exceptions.get(_name(package))
        if excepted is not None and excepted == license_name:
            continue
        bad.append(f"{package}: {license_name or 'UNKNOWN'}")
    return bad


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dependency license gate")
    parser.add_argument("format", choices=["pip", "npm"])
    parser.add_argument("reports", nargs="+")
    parser.add_argument("--exceptions", default=".license-exceptions.json")
    args = parser.parse_args(argv)
    reader = from_pip if args.format == "pip" else from_npm
    try:
        packages: dict[str, str] = {}
        for report in args.reports:
            packages |= reader(json.loads(Path(report).read_text(encoding="utf-8")))
        bad = violations(packages, load_exceptions(Path(args.exceptions)))
    except LicenseError as error:
        print(f"error: {error}")
        return 2
    for line in bad:
        print(f"Not allowed: {line}")
    if bad:
        print("Allowed licenses and how to add an exception: docs/CODING_STANDARDS.md, section 4.")
        return 1
    print(f"License gate: {len(packages)} packages, all allowed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
