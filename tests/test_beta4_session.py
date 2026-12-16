"""Offline lifecycle tests against the actual Worker OAuth owner method."""
import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "custom_components/stellantis_vehicles/client/psa/client.py"

class WorkerSessionTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self, failure=None):
        tree = ast.parse(SOURCE.read_text())
        owner = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "StellantisOauth")
        method = next(n for n in owner.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "get_oauth_code")
        method.decorator_list = []
        session = SimpleNamespace()
        class Context:
            entered = False
            exited = False
            async def __aenter__(self):
                self.entered = True
                return session
            async def __aexit__(self, *exc):
                self.exited = True
        context = Context()
        fetch = AsyncMock(return_value="fake-code", side_effect=failure)
        namespace = {"aiohttp": SimpleNamespace(ClientSession=lambda: context),
                     "normalized_worker_url": lambda value: value,
                     "WorkerOAuthError": RuntimeError, "get_code_from_worker": fetch}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[])), str(SOURCE), "exec"), namespace)
        instance = SimpleNamespace(logger_filter=SimpleNamespace(add_custom_value=lambda value: None),
                                   get_oauth_url=lambda: "https://example.invalid")
        try:
            result = await namespace["get_oauth_code"](instance, "dummy", "dummy", "https://a.b.workers.dev/", "dummy", True)
            self.assertEqual(result, {"code": "fake-code"})
            self.assertIsNone(failure)
        except (RuntimeError, asyncio.CancelledError) as exc:
            self.assertIs(exc, failure)
        self.assertTrue(context.entered)
        self.assertTrue(context.exited)
        self.assertIs(fetch.call_args.args[0], session)

    async def test_success_closes(self):
        await self.exercise()

    async def test_error_closes(self):
        await self.exercise(RuntimeError("fake failure"))

    async def test_cancellation_closes(self):
        await self.exercise(asyncio.CancelledError())
