"""Offline checks of the actual diagnostics exception-redaction helper."""
import ast
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "custom_components/stellantis_vehicles/diagnostics.py"

class DiagnosticsPrivacyTests(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(SOURCE.read_text())
        helper = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_safe_exception_category")
        ns = {}
        exec(compile(ast.Module(body=[helper], type_ignores=[]), str(SOURCE), "exec"), ns)
        self.category = ns["_safe_exception_category"]

    def test_only_fixed_categories_are_exported(self):
        self.assertIsNone(self.category(None))
        self.assertEqual(self.category(TimeoutError("https://example.invalid/?token=SYNTHETIC")), "timeout")
        self.assertEqual(self.category(RuntimeError("password=SYNTHETIC")), "update_failed")

    def test_never_stringifies_exception(self):
        class SensitiveError(Exception):
            def __repr__(self):
                raise AssertionError("repr must not be called")
            def __str__(self):
                raise AssertionError("str must not be called")
        self.assertEqual(self.category(SensitiveError()), "update_failed")

    def test_coordinator_uses_safe_category(self):
        tree = ast.parse(SOURCE.read_text())
        owner = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_coordinator_diagnostics")
        calls = [n for n in ast.walk(owner) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
        self.assertTrue(any(n.func.id == "_safe_exception_category" for n in calls))
        self.assertFalse(any(n.func.id == "repr" for n in calls))
