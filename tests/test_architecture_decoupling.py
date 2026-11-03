"""Architectural decoupling and non-circular dependency tests."""

import ast
from pathlib import Path
import pytest


def get_imported_modules(file_path: Path) -> set[str]:
    """Parse a Python file using AST and extract all top-level imported module names."""
    imports = set()
    with open(file_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=str(file_path))

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.add(node.module)
    return imports


def test_sar_decoupling():
    """Verify core/sar does NOT import core/ais or core/cmems."""
    sar_dir = Path(__file__).resolve().parent.parent / "core" / "sar"
    for py_file in sar_dir.glob("*.py"):
        imported = get_imported_modules(py_file)
        for imp in imported:
            assert not imp.startswith("core.ais"), f"{py_file.name} illegal import: {imp}"
            assert not imp.startswith("core.cmems"), f"{py_file.name} illegal import: {imp}"


def test_ais_decoupling():
    """Verify core/ais does NOT import core/sar or core/cmems."""
    ais_dir = Path(__file__).resolve().parent.parent / "core" / "ais"
    for py_file in ais_dir.glob("*.py"):
        imported = get_imported_modules(py_file)
        for imp in imported:
            assert not imp.startswith("core.sar"), f"{py_file.name} illegal import: {imp}"
            assert not imp.startswith("core.cmems"), f"{py_file.name} illegal import: {imp}"


def test_cmems_decoupling():
    """Verify core/cmems does NOT import core/sar or core/ais."""
    cmems_dir = Path(__file__).resolve().parent.parent / "core" / "cmems"
    for py_file in cmems_dir.glob("*.py"):
        imported = get_imported_modules(py_file)
        for imp in imported:
            assert not imp.startswith("core.sar"), f"{py_file.name} illegal import: {imp}"
            assert not imp.startswith("core.ais"), f"{py_file.name} illegal import: {imp}"


def test_contracts_decoupling():
    """Verify core/contracts does NOT import any domain engine (sar, ais, cmems)."""
    contracts_dir = Path(__file__).resolve().parent.parent / "core" / "contracts"
    for py_file in contracts_dir.glob("*.py"):
        imported = get_imported_modules(py_file)
        for imp in imported:
            assert not imp.startswith("core.sar"), f"{py_file.name} illegal import: {imp}"
            assert not imp.startswith("core.cmems"), f"{py_file.name} illegal import: {imp}"
            # contracts only import types/ais_contract inside detection_contract
            if py_file.name != "detection_contract.py":
                assert not imp.startswith("core.ais"), f"{py_file.name} illegal import: {imp}"
