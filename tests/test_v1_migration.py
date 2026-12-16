"""Offline migration invariants; no Home Assistant import or network."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "stellantis_vehicles"


class V1MigrationTests(unittest.IsolatedAsyncioTestCase):
    def test_domain_and_config_schema_are_not_downgraded(self):
        manifest = json.loads((COMPONENT / "manifest.json").read_text())
        self.assertEqual(manifest["domain"], "stellantis_vehicles")
        self.assertEqual(manifest["version"].split("-beta")[0], "2026.12.1")
        major, minor, patch = map(int, manifest["version"].split("-beta")[0].split("."))
        self.assertEqual(int(f"{major}{minor:02}{patch:02}"), 20261201)
        self.assertGreater(20261201, 20261003)

    def test_upstream_platforms_present_and_old_monolith_removed(self):
        for relative in (
            "client/registry.py", "client/psa/client.py",
            "client/leapmotor/client.py", "client/uconnect/client.py",
            "client_base.py", "worker_oauth_client.py",
        ):
            self.assertTrue((COMPONENT / relative).is_file(), relative)
        self.assertFalse((COMPONENT / "stellantis.py").exists())
        self.assertFalse((COMPONENT / "configs.json").exists())
        self.assertFalse((COMPONENT / "otp").exists())

    def test_manual_callback_decoded_once_before_form_encoding(self):
        import re
        from urllib.parse import unquote_plus, urlencode, parse_qs

        path = COMPONENT / "utils.py"
        tree = ast.parse(path.read_text())
        method = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                      and n.name == "extract_oauth_code")
        ns = {"re": re, "unquote_plus": unquote_plus}
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), "exec"), ns)
        extract = ns["extract_oauth_code"]
        expected = "A+B%2F/"
        for value in (
            "mypeugeot://oauth2redirect/nl?code=A%2BB%252F%2F&scope=openid",
            "code=A%2BB%252F%2F&scope=openid",
            "A%2BB%252F%2F&scope=openid",
            expected,
        ):
            with self.subTest(value=value):
                code = extract(value)
                self.assertEqual(code, expected)
                self.assertEqual(parse_qs(urlencode({"code": code}))["code"], [expected])

    async def test_psa_authorization_code_exchange_uses_upstream_form_post(self):
        path = COMPONENT / "client/psa/client.py"
        tree = ast.parse(path.read_text())
        owner = next(n for n in tree.body if isinstance(n, ast.ClassDef)
                     and n.name == "StellantisOauth")
        method = next(n for n in owner.body if isinstance(n, ast.AsyncFunctionDef)
                      and n.name == "get_access_token")
        method.decorator_list = []
        endpoint = "https://example.invalid/access_token"
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        form = {"grant_type": "authorization_code", "code": "synthetic-code"}
        tokens = {"access_token": "fake-access", "refresh_token": "fake-refresh"}
        mask = []
        request = AsyncMock(return_value=tokens)
        fake = SimpleNamespace(
            replace_placeholders=lambda value: value,
            apply_dict_params=lambda value: dict(value),
            make_http_request=request,
            logger_filter=SimpleNamespace(add_custom_value=mask.append),
        )
        ns = {"OAUTH_TOKEN_URL": endpoint, "OAUTH_TOKEN_HEADERS": headers,
              "OAUTH_GET_TOKEN_QUERY_PARAMS": form,
              "_log_http_exchange": lambda *args: None}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[])),
                     str(path), "exec"), ns)
        result = await ns["get_access_token"](fake)
        self.assertEqual(result, tokens)
        request.assert_awaited_once_with(endpoint, "POST", headers, data=form)
        self.assertIn("fake-access", mask)
        self.assertIn("fake-refresh", mask)


if __name__ == "__main__":
    unittest.main()
