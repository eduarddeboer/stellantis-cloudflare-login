"""Offline tests for the existing single Home Assistant Worker OAuth client."""
from __future__ import annotations

import asyncio
import ast
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "custom_components" / "stellantis_vehicles" / "worker_oauth_client.py"
spec = importlib.util.spec_from_file_location("stellantis_worker_client", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

ENDPOINT = "https://testworker.example.workers.dev/"
API_KEY = "abcdefghijklmnopqrstuvwxyz123456"


class FakeResponse:
    def __init__(self, status, data):
        self.status, self.data = status, data

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self):
        return self.data


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def post(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.response


class WorkerClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_code_obtained_only_from_explicit_owned_worker(self):
        session = FakeSession(FakeResponse(200, {"code": "not-a-real-code"}))
        code = await module.get_code_from_worker(
            session, email="example@example.invalid", password="example-not-real",
            authorize_url="https://example.invalid/am/oauth2/authorize",
            api_key=API_KEY, worker_url=ENDPOINT, confirmed=True,
        )
        self.assertEqual(code, "not-a-real-code")
        self.assertEqual(len(session.calls), 1)
        args, kwargs = session.calls[0]
        self.assertEqual(args, (ENDPOINT,))
        self.assertIs(kwargs["allow_redirects"], False)
        self.assertEqual(kwargs["headers"]["Authorization"], f"Bearer {API_KEY}")
        self.assertEqual(kwargs["json"]["password"], "example-not-real")

    async def test_unconfirmed_worker_never_receives_credentials(self):
        session = FakeSession(FakeResponse(200, {"code": "unused"}))
        with self.assertRaises(module.WorkerOAuthError):
            await module.get_code_from_worker(
                session, email="example@example.invalid", password="secret-not-real",
                authorize_url="https://example.invalid", api_key=API_KEY,
                worker_url=ENDPOINT, confirmed=False,
            )
        self.assertEqual(session.calls, [])

    async def test_unauthorized_and_malformed_responses_fail_closed(self):
        for status, data in [(401, {}), (302, {}), (200, {"code": ""}), (200, ["code"]), (200, {"message": "secret-not-real"})]:
            session = FakeSession(FakeResponse(status, data))
            with self.assertRaises(module.WorkerOAuthError) as ctx:
                await module.get_code_from_worker(
                    session, email="example@example.invalid", password="secret-not-real",
                    authorize_url="https://example.invalid", api_key=API_KEY,
                    worker_url=ENDPOINT, confirmed=True,
                )
            self.assertNotIn("secret-not-real", str(ctx.exception))
            self.assertNotIn("example@example.invalid", str(ctx.exception))

    async def test_worker_url_rejects_untrusted_origin(self):
        for url in ["http://testworker.example.workers.dev/",
                    "https://testworker.example.workers.dev.evil.invalid/",
                    "https://testworker.example.workers.dev/anything",
                    "https://testworker.example.workers.dev/?code=bad",
                    "https://user:password@testworker.example.workers.dev/",
                    "https://testworker.example.workers.dev:8443/"]:
            self.assertIsNone(module.normalized_worker_url(url), url)


    async def test_http_401_is_typed_key_rejection_not_generic_worker_failure(self):
        session = FakeSession(FakeResponse(401, {"message": "untrusted-worker-text"}))
        with self.assertRaises(module.WorkerOAuthKeyRejected) as ctx:
            await module.get_code_from_worker(
                session, email="example@example.invalid", password="secret-not-real",
                authorize_url="https://example.invalid", api_key=API_KEY,
                worker_url=ENDPOINT, confirmed=True,
            )
        self.assertNotIn("untrusted-worker-text", str(ctx.exception))

    async def test_other_http_failures_do_not_masquerade_as_invalid_key(self):
        session = FakeSession(FakeResponse(403, {"message": "irrelevant"}))
        with self.assertRaises(module.WorkerOAuthError) as ctx:
            await module.get_code_from_worker(
                session, email="example@example.invalid", password="secret-not-real",
                authorize_url="https://example.invalid", api_key=API_KEY,
                worker_url=ENDPOINT, confirmed=True,
            )
        self.assertNotIsInstance(ctx.exception, module.WorkerOAuthKeyRejected)


    async def test_worker_failure_reports_only_allowlisted_stage_and_reason(self):
        session = FakeSession(FakeResponse(502, {"stage": "login_email_fill", "reason": "timeout", "message": "SECRET"}))
        with self.assertLogs(module.__name__, level="WARNING") as logs:
            with self.assertRaises(module.WorkerOAuthError) as ctx:
                await module.get_code_from_worker(
                    session, email="test@example.invalid", password="secret-not-real",
                    authorize_url="https://example.invalid", api_key=API_KEY,
                    worker_url=ENDPOINT, confirmed=True,
                )
        self.assertIn("stage=login_email_fill; reason=timeout", str(ctx.exception))
        self.assertNotIn("SECRET", str(logs.output))
        self.assertNotIn("secret-not-real", str(logs.output))
        self.assertEqual(module.safe_worker_failure(502, {"stage": ["secret"], "reason": "secret"}), "HTTP 502")


class ControlOwnershipTests(unittest.TestCase):
    def test_ha_remote_login_has_no_legacy_http_post(self):
        path = ROOT / "custom_components/stellantis_vehicles/client/psa/client.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        owner = next(c for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "StellantisOauth")
        get_code = next(f for f in owner.body if isinstance(f, ast.AsyncFunctionDef) and f.name == "get_oauth_code")
        calls = {n.func.attr for n in ast.walk(get_code) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
        self.assertIn("get_oauth_url", calls)
        self.assertNotIn("make_http_request", calls)
        self.assertIn("get_code_from_worker", {n.func.id for n in ast.walk(get_code) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)})

    def test_no_default_third_party_worker(self):
        constants = (ROOT / "custom_components/stellantis_vehicles/client/psa/const.py").read_text(encoding="utf-8")
        self.assertNotIn("onrender.com", constants)
        flow = (ROOT / "custom_components/stellantis_vehicles/config_flow.py").read_text(encoding="utf-8")
        self.assertIn("vol.Optional(FIELD_OAUTH_CODE_URL, default=default_oauth_code_url or", flow)
        self.assertIn("worker_url = normalized_worker_url(selected_url)", flow)

    def test_all_localized_remote_forms_require_owned_worker(self):
        import json
        translations = ROOT / "custom_components/stellantis_vehicles/translations"
        for file in translations.glob("*.json"):
            data = json.loads(file.read_text(encoding="utf-8"))
            remote = data.get("config", {}).get("step", {}).get("oauth_worker")
            with self.subTest(locale=file.stem):
                self.assertIsNotNone(remote)
                self.assertEqual(set(remote["data"]), {"oauth_code_url", "oauth_worker_api_key", "oauth_worker_trust_confirm", "oauth_manual_mode"})
                credentials = data["config"]["step"]["oauth_remote"]["data"]
                self.assertEqual(set(credentials), {"email", "password", "oauth_manual_mode"})
                self.assertNotIn("oauth_remote_link", remote.get("description", ""))
                self.assertIn("oauth_code_url", remote.get("data", {}))
                self.assertIn("{worker_setup_doc_link}", remote["description"])
                self.assertNotIn("https://", remote["description"])
                self.assertNotIn("http://", remote["description"])



class ConfigFlowReauthTests(unittest.IsolatedAsyncioTestCase):
    """Exercise the actual two-step config flow with mocked network."""
    @classmethod
    def setUpClass(cls):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        tree = ast.parse((ROOT / "custom_components/stellantis_vehicles/config_flow.py").read_text())
        owner = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "StellantisVehiclesConfigFlow")
        names = {"async_step_oauth_worker", "async_step_oauth_remote", "_worker_setup_form"}
        methods = [n for n in owner.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names]
        cls.preflight = AsyncMock()
        cls.sleep = AsyncMock()
        class Session:
            async def __aenter__(self): return self
            async def __aexit__(self, *exc): return False
        ns = {
            "FIELD_OAUTH_CODE_URL": "oauth_code_url", "FIELD_OAUTH_WORKER_API_KEY": "oauth_worker_api_key",
            "FIELD_OAUTH_WORKER_TRUST": "oauth_worker_trust_confirm", "FIELD_OAUTH_MANUAL_MODE": "oauth_manual_mode",
            "CONF_EMAIL": "email", "CONF_PASSWORD": "password",
            "normalized_worker_url": module.normalized_worker_url, "valid_worker_key": module.valid_worker_key,
            "WorkerOAuthKeyRejected": module.WorkerOAuthKeyRejected, "WorkerPreflightError": module.WorkerPreflightError,
            "check_worker_setup": cls.preflight, "aiohttp": SimpleNamespace(ClientSession=Session),
            "asyncio": SimpleNamespace(sleep=cls.sleep), "monotonic": lambda: 100.0,
            "OAUTH_WORKER_SCHEMA": lambda url=None: {"url": url},
            "TRANSLATION_PLACEHOLDERS": {"worker_setup_doc_link": "https://example.invalid/setup"},
            "OAUTH_REMOTE_SCHEMA": lambda email=None: {"email": email},
        }
        exec(compile(ast.Module(body=methods, type_ignores=[]), "<flow>", "exec"), ns)
        cls.methods = {name: ns[name] for name in names}

    def setUp(self):
        from unittest.mock import AsyncMock, Mock
        self.preflight.reset_mock(side_effect=True, return_value=True)
        self.preflight.return_value = None
        self.sleep.reset_mock()
        class Flow:
            def async_show_form(self, **kwargs): return kwargs
            async def async_step_get_access_token(self): return {"result": "token_stage"}
            async def async_step_oauth_manual(self): return {"result": "manual"}
        from types import SimpleNamespace
        for name, method in self.methods.items():
            setattr(Flow, name, method)
        self.flow = Flow()
        self.flow.data = {}
        self.flow._verified_worker = None
        self.flow._worker_browser_ready_at = 0
        self.flow.stellantis = SimpleNamespace(
            get_oauth_url=lambda: "https://example.invalid/authorize",
            get_oauth_code=AsyncMock(return_value={"code": "synthetic"}),
            save_config=Mock(),
        )

    def values(self, url=ENDPOINT, key=API_KEY, confirmed=True):
        values = {"oauth_code_url": url, "oauth_worker_trust_confirm": confirmed}
        if key is not None: values["oauth_worker_api_key"] = key
        return values

    async def test_direct_credential_step_without_preflight_is_blocked(self):
        result = await self.flow.async_step_oauth_remote({"email": "dummy", "password": "dummy"})
        self.assertEqual(result["step_id"], "oauth_worker")
        self.assertEqual(result["description_placeholders"], {"worker_setup_doc_link": "https://example.invalid/setup"})
        self.flow.stellantis.get_oauth_code.assert_not_called()

    async def test_success_preflight_then_credentials(self):
        result = await self.flow.async_step_oauth_worker(self.values())
        self.assertEqual(result["step_id"], "oauth_remote")
        self.assertEqual(set(result["data_schema"]), {"email"})
        self.assertEqual(self.flow.data, {})
        self.preflight.assert_awaited_once()
        self.flow.stellantis.get_oauth_code.assert_not_called()
        result = await self.flow.async_step_oauth_remote({"email": "dummy", "password": "synthetic"})
        self.assertEqual(result["result"], "token_stage")
        self.assertEqual(self.flow.data["oauth_worker_api_key"], API_KEY)
        self.assertIsNone(self.flow._verified_worker)
        self.sleep.assert_awaited_with(20)

    async def test_saved_key_reuse_only_for_canonical_same_worker(self):
        self.flow.data.update(oauth_code_url=ENDPOINT, oauth_worker_api_key=API_KEY)
        result = await self.flow.async_step_oauth_worker(self.values("https://TESTWORKER.example.workers.dev", None))
        self.assertEqual(result["step_id"], "oauth_remote")
        self.assertEqual(self.preflight.call_args.kwargs["api_key"], API_KEY)
        self.preflight.reset_mock()
        result = await self.flow.async_step_oauth_worker(self.values("https://other.example.workers.dev/", None))
        self.assertEqual(result["errors"], {"oauth_worker_api_key": "worker_key_required"})
        self.assertIsNone(self.flow._verified_worker)
        self.preflight.assert_not_called()

    async def test_new_key_for_new_worker(self):
        self.flow.data.update(oauth_code_url=ENDPOINT, oauth_worker_api_key=API_KEY)
        key = "new-synthetic-key-1234567890"
        result = await self.flow.async_step_oauth_worker(self.values("https://other.example.workers.dev/", key))
        self.assertEqual(result["step_id"], "oauth_remote")
        self.assertEqual(self.preflight.call_args.kwargs["api_key"], key)

    async def test_invalid_url_key_or_consent_no_network(self):
        for values, expected in [
            (self.values("https://invalid.example/"), "oauth_code_url"),
            (self.values(key=None), "oauth_worker_api_key"),
            (self.values(key="too-short"), "oauth_worker_api_key"),
            (self.values(confirmed=False), "oauth_worker_trust_confirm"),
        ]:
            result = await self.flow.async_step_oauth_worker(values)
            self.assertIn(expected, result["errors"])
            self.assertNotIn(API_KEY, repr(result))
        self.preflight.assert_not_called()

    async def test_failed_preflight_does_not_open_credentials(self):
        self.preflight.side_effect = module.WorkerPreflightError("worker_setup_bindings")
        result = await self.flow.async_step_oauth_worker(self.values())
        self.assertEqual(result["errors"], {"base": "worker_setup_bindings"})
        self.assertIsNone(self.flow._verified_worker)
        self.flow.stellantis.get_oauth_code.assert_not_called()

    async def test_rejected_key_after_preflight_returns_to_setup(self):
        await self.flow.async_step_oauth_worker(self.values())
        self.flow.stellantis.get_oauth_code.side_effect = module.WorkerOAuthKeyRejected("synthetic")
        result = await self.flow.async_step_oauth_remote({"email": "dummy", "password": "synthetic"})
        self.assertEqual(result["step_id"], "oauth_worker")
        self.assertEqual(result["errors"], {"oauth_worker_api_key": "worker_key_rejected"})
        self.assertIsNone(self.flow._verified_worker)
        self.assertEqual(self.flow.data, {})

    async def test_login_error_does_not_echo_password_or_key(self):
        await self.flow.async_step_oauth_worker(self.values())
        self.flow.stellantis.get_oauth_code.side_effect = RuntimeError("PRIVATE-PAYLOAD")
        result = await self.flow.async_step_oauth_remote({"email": "dummy", "password": "PRIVATE-PASSWORD"})
        self.assertEqual(result["errors"], {"base": "get_oauth_code"})
        for secret in ("PRIVATE-PAYLOAD", "PRIVATE-PASSWORD", API_KEY):
            self.assertNotIn(secret, repr(result))

    async def test_manual_fallback_no_network(self):
        result = await self.flow.async_step_oauth_worker({"oauth_manual_mode": True})
        self.assertEqual(result, {"result": "manual"})
        self.preflight.assert_not_called()

    async def test_manual_fallback_from_credentials_without_dummy_values(self):
        await self.flow.async_step_oauth_worker(self.values())
        result = await self.flow.async_step_oauth_remote({"oauth_manual_mode": True})
        self.assertEqual(result, {"result": "manual"})
        self.flow.stellantis.get_oauth_code.assert_not_called()
        self.assertIsNone(self.flow._verified_worker)

    async def test_missing_login_values_do_not_contact_worker(self):
        await self.flow.async_step_oauth_worker(self.values())
        result = await self.flow.async_step_oauth_remote({"email": "dummy"})
        self.assertEqual(result["errors"], {"base": "worker_login_required"})
        self.flow.stellantis.get_oauth_code.assert_not_called()

    def test_key_rejected_has_dutch_and_english_translations(self):
        import json
        for locale in ("nl", "en"):
            path = ROOT / "custom_components/stellantis_vehicles/translations" / (locale + ".json")
            self.assertIn("worker_key_rejected", json.loads(path.read_text())["config"]["error"])


class OfflineOAuthChainTests(unittest.IsolatedAsyncioTestCase):
    """Use the actual OAuth flow owner with fake tokens; no HA or network imports."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import copy
        from datetime import datetime, timedelta
        from uuid import uuid4
        file = ROOT / "custom_components" / "stellantis_vehicles" / "config_flow.py"
        tree = ast.parse(file.read_text(encoding="utf-8"))
        owner = next(n for n in tree.body if isinstance(n, ast.ClassDef)
                     and n.name == "StellantisVehiclesConfigFlow")
        names = ("async_step_oauth_remote", "async_step_get_access_token")
        methods = [copy.deepcopy(n) for n in owner.body
                   if isinstance(n, ast.AsyncFunctionDef) and n.name in names]
        if {m.name for m in methods} != set(names):
            raise AssertionError("Expected the canonical OAuth flow methods")
        for method in methods:
            method.decorator_list = []
        ns = {
            "CONF_EMAIL": "email", "CONF_PASSWORD": "password",
            "FIELD_OAUTH_CODE_URL": "oauth_code_url",
            "FIELD_OAUTH_WORKER_API_KEY": "oauth_worker_api_key",
            "FIELD_OAUTH_WORKER_TRUST": "oauth_worker_trust_confirm",
            "FIELD_OAUTH_MANUAL_MODE": "oauth_manual_mode",
            "FIELD_REMOTE_COMMANDS": "remote_commands",
            "SOURCE_RECONFIGURE": "reconfigure",
            "TRANSLATION_PLACEHOLDERS": {},
            "normalized_worker_url": module.normalized_worker_url,
            "WorkerOAuthKeyRejected": module.WorkerOAuthKeyRejected,
            "OAUTH_REMOTE_SCHEMA": lambda email=None: {"email": email},
            "asyncio": __import__("types").SimpleNamespace(sleep=__import__("unittest.mock", fromlist=["AsyncMock"]).AsyncMock()),
            "monotonic": lambda: 100.0,
            "OTP_CONFIGURE_SCHEMA": lambda enabled=False: {"remote_commands_default": enabled},
            "get_datetime": lambda: datetime(2026, 11, 17, 12, 0, 0),
            "timedelta": timedelta, "uuid4": uuid4,
        }
        exec(compile(ast.fix_missing_locations(ast.Module(
            body=methods, type_ignores=[])), str(file), "exec"), ns)
        cls.remote = ns["async_step_oauth_remote"]
        cls.token = ns["async_step_get_access_token"]

    def fake_flow(self, *, existing_remote=False, source="user"):
        class FakeStellantis:
            def __init__(self):
                self.saved = []
                self.requests = []
            async def get_oauth_code(self, email, password, url, **kwargs):
                self.requests.append("worker_code")
                assert email == "tester@example.invalid"
                assert password == "fake-password-not-real"
                assert kwargs["worker_trust_confirm"] is True
                return {"code": "FAKE-CODE-NOT-REAL"}
            async def get_access_token(self):
                self.requests.append("token_exchange")
                assert {"oauth_code": "FAKE-CODE-NOT-REAL"} in self.saved
                return {"access_token": "FAKE-ACCESS-ONLY", "refresh_token": "FAKE-REFRESH-ONLY",
                        "expires_in": 3600}
            def save_config(self, config):
                self.saved.append(config)
            async def hass_notify(self, *args):
                self.requests.append("notify")

        class FakeFlow:
            def __init__(self, parent):
                self.source = source
                self.data = {"remote_commands": existing_remote}
                self._verified_worker = (ENDPOINT, API_KEY)
                self._worker_browser_ready_at = 0
                self.errors = {}
                self.stellantis = FakeStellantis()
                self.async_step_oauth_remote = type(parent).remote.__get__(self, FakeFlow)
                self.async_step_get_access_token = type(parent).token.__get__(self, FakeFlow)
            def async_show_form(self, **kwargs):
                return {"type": "form", **kwargs}
            def get_error_message(self, *_):
                return "fixed-error"
            def async_abort(self, **kwargs):
                return {"type": "abort", **kwargs}
            async def async_step_oauth_mode(self):
                return {"type": "oauth_mode"}
            async def async_step_otp(self):
                return {"type": "otp"}
            async def async_step_options(self):
                return {"type": "options"}
            async def async_step_final(self):
                return {"type": "final"}
        return FakeFlow(self)

    async def test_code_exchanged_and_tokens_saved_without_ui_exposure(self):
        flow = self.fake_flow()
        outcome = await flow.async_step_oauth_remote({
            "email": "tester@example.invalid", "password": "fake-password-not-real",
        })
        self.assertEqual(outcome["step_id"], "get_access_token")
        self.assertEqual(flow.stellantis.requests, ["worker_code", "token_exchange"])
        self.assertEqual(flow.stellantis.saved[0], {"oauth_code": "FAKE-CODE-NOT-REAL"})
        tokens = flow.data["oauth"]
        self.assertEqual(tokens["access_token"], "FAKE-ACCESS-ONLY")
        self.assertEqual(tokens["refresh_token"], "FAKE-REFRESH-ONLY")
        self.assertIn("2026-11-17T13:00:00", tokens["expires_in"])
        self.assertEqual(outcome["data_schema"]["remote_commands_default"], False)
        for secret in ("FAKE-CODE-NOT-REAL", "FAKE-ACCESS-ONLY", "FAKE-REFRESH-ONLY", API_KEY):
            self.assertNotIn(secret, repr(outcome))

    async def test_initial_configuration_keeps_remote_commands_disabled(self):
        flow = self.fake_flow()
        # This step is reached only after a successful Worker OAuth code step.
        flow.stellantis.save_config({"oauth_code": "FAKE-CODE-NOT-REAL"})
        result = await flow.async_step_get_access_token()
        self.assertEqual(result["step_id"], "get_access_token")
        next_step = await flow.async_step_get_access_token({"remote_commands": False})
        self.assertEqual(next_step, {"type": "options"})
        self.assertFalse(flow.data["remote_commands"])
        self.assertTrue(flow.data["customer_id"].startswith("MN-"))
        self.assertNotIn("otp", flow.stellantis.requests)

    async def test_reauth_preserves_existing_remote_commands_default(self):
        flow = self.fake_flow(existing_remote=True, source="reauth")
        flow.data["customer_id"] = "EXISTING-NO-REAL-ACCOUNT"
        # Reauth has the same prerequisite: a saved authorization code.
        flow.stellantis.save_config({"oauth_code": "FAKE-CODE-NOT-REAL"})
        outcome = await flow.async_step_get_access_token()
        self.assertTrue(outcome["data_schema"]["remote_commands_default"])
        result = await flow.async_step_get_access_token({"remote_commands": True})
        self.assertEqual(result, {"type": "otp"})
        self.assertEqual(flow.data["customer_id"], "EXISTING-NO-REAL-ACCOUNT")

    async def test_token_exchange_failure_never_persists_tokens(self):
        flow = self.fake_flow()
        async def unavailable():
            raise RuntimeError("simulated backend outage")
        flow.stellantis.get_access_token = unavailable
        result = await flow.async_step_get_access_token()
        self.assertEqual(result, {"type": "oauth_mode"})
        self.assertNotIn("oauth", flow.data)
        self.assertTrue(flow.errors)


class OfflineOAuthRefreshTests(unittest.IsolatedAsyncioTestCase):
    """Exercise canonical refresh methods with fake backends and no HTTP."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import copy
        from datetime import datetime, timedelta
        file = ROOT / "custom_components" / "stellantis_vehicles" / "client" / "psa" / "client.py"
        tree = ast.parse(file.read_text(encoding="utf-8"))
        names = {"refresh_oauth_token_request", "_refresh_oauth_token_request"}
        methods = []
        for owner in tree.body:
            if isinstance(owner, ast.ClassDef):
                methods.extend(copy.deepcopy(method) for method in owner.body
                               if isinstance(method, ast.AsyncFunctionDef)
                               and method.name in names)
        if {method.name for method in methods} != names:
            raise AssertionError("Expected canonical OAuth refresh owner methods")
        for method in methods:
            method.decorator_list = []
        class ConfigEntryAuthFailed(Exception):
            pass
        class CommunicationError(Exception):
            pass
        ns = {
            "asyncio": asyncio,
            "ConfigEntryAuthFailed": ConfigEntryAuthFailed,
            "CommunicationError": CommunicationError,
            "RateLimitException": Exception,
            "OAUTH_TOKEN_URL": "https://example.invalid/token",
            "OAUTH_REFRESH_TOKEN_QUERY_PARAMS": {"grant_type": "refresh_token"},
            "OAUTH_TOKEN_HEADERS": {"Authorization": "FAKE-HEADER"},
            "get_datetime": lambda: datetime(2026, 11, 17, 12, 0, 0),
            "timedelta": timedelta,
            "_log_http_exchange": lambda *args: None,
            "_LOGGER": type("Logger", (), {"debug": lambda *args: None})(),
        }
        exec(compile(ast.fix_missing_locations(ast.Module(
            body=methods, type_ignores=[])), str(file), "exec"), ns)
        cls.refresh = ns["refresh_oauth_token_request"]
        cls.rotate = ns["_refresh_oauth_token_request"]

    def fake_owner(self):
        class Mask:
            def __init__(self):
                self.items = []
            def add_custom_value(self, val):
                self.items.append(val)
        class Fake:
            _shutting_down = False
            _oauth_rejected_refresh_token = None
            def __init__(self, parent):
                self._oauth_refresh_lock = asyncio.Lock()
                self._config = {"oauth": {"access_token": "OLD-ACCESS", "refresh_token": "OLD-REFRESH"}}
                self.logger_filter = Mask()
                self.http_calls = 0
                self.persisted = []
                self._refresh_oauth_token_request = type(parent).rotate.__get__(self, Fake)
                self.refresh_oauth_token_request = type(parent).refresh.__get__(self, Fake)
            def get_config(self, key):
                return self._config.get(key)
            def apply_query_params(self, url, params):
                assert url == "https://example.invalid/token"
                return "https://example.invalid/token?grant_type=refresh_token&refresh_token=OLD-REFRESH"
            def apply_dict_params(self, headers):
                return dict(headers)
            async def make_http_request(self, url, method, headers):
                self.http_calls += 1
                await asyncio.sleep(0)
                return {"access_token": "NEW-ACCESS", "refresh_token": "NEW-REFRESH", "expires_in": 3600}
            def save_config(self, values):
                self._config.update(values)
            def update_stored_config(self, key, values):
                self.persisted.append((key, values))
        return Fake(self)

    async def test_refresh_rotates_and_persists_both_tokens(self):
        instance = self.fake_owner()
        await instance.refresh_oauth_token_request()
        self.assertEqual(instance.http_calls, 1)
        self.assertEqual(instance.get_config("oauth")["access_token"], "NEW-ACCESS")
        self.assertEqual(instance.get_config("oauth")["refresh_token"], "NEW-REFRESH")
        self.assertEqual(instance.persisted[0][0], "oauth")
        self.assertEqual(instance.persisted[0][1], instance.get_config("oauth"))
        self.assertIn("OLD-REFRESH", instance.logger_filter.items)

    async def test_stale_refresh_and_simultaneous_refresh_do_not_duplicate(self):
        instance = self.fake_owner()
        await asyncio.gather(instance.refresh_oauth_token_request("OLD-ACCESS"),
                             instance.refresh_oauth_token_request("OLD-ACCESS"))
        self.assertEqual(instance.http_calls, 1)
        self.assertEqual(len(instance.persisted), 1)
        await instance.refresh_oauth_token_request("OLD-ACCESS")
        self.assertEqual(instance.http_calls, 1)

    async def test_missing_token_fields_never_persists_broken_refresh(self):
        instance = self.fake_owner()
        async def incomplete(*args):
            instance.http_calls += 1
            return {"access_token": "NEW-ACCESS", "expires_in": 3600}
        instance.make_http_request = incomplete
        with self.assertRaises(KeyError):
            await instance.refresh_oauth_token_request()
        self.assertEqual(instance.get_config("oauth")["refresh_token"], "OLD-REFRESH")
        self.assertEqual(instance.persisted, [])


class OAuthHttpPrivacyTests(unittest.TestCase):
    """Exercise the canonical HTTP debug logger without enabling anonymization.

    No Home Assistant imports, real tokens, network, or runtime writes.
    """

    @classmethod
    def setUpClass(cls):
        import copy
        import logging
        from urllib.parse import urlsplit

        path = ROOT / "custom_components" / "stellantis_vehicles" / "client" / "psa" / "client.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        selected = [copy.deepcopy(n) for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name in ("_safe_http_endpoint", "_log_http_exchange")]
        assert len(selected) == 2, "Expected the two existing HTTP logger functions"

        class LogCapture:
            def __init__(self):
                self.messages = []
            def isEnabledFor(self, _level):
                return True
            def debug(self, template, *args):
                self.messages.append(template % args)

        cls.capture = LogCapture()
        scope = {"logging": logging, "urlsplit": urlsplit, "_LOGGER": cls.capture}
        mod = ast.fix_missing_locations(ast.Module(body=selected, type_ignores=[]))
        exec(compile(mod, str(path), "exec"), scope)
        # Functions attached to a test class are descriptors: bind them as
        # staticmethods so unittest does not inject an unintended `self`.
        cls.safe_endpoint = staticmethod(scope["_safe_http_endpoint"])
        cls.log_exchange = staticmethod(scope["_log_http_exchange"])

    def setUp(self):
        self.capture.messages.clear()

    def test_oauth_exchange_debug_never_logs_secrets_without_anonymization(self):
        url = ("https://idpcvs.peugeot.com/am/oauth2/access_token?"
               "grant_type=authorization_code&code=FAKE-CODE-ONLY-TEST")
        self.log_exchange(
            url,
            {"Authorization": "Basic FAKE-APP-CREDENTIALS-ONLY-TEST"},
            {"access_token": "FAKE-ACCESS-ONLY-TEST",
             "refresh_token": "FAKE-REFRESH-ONLY-TEST",
             "id_token": "FAKE-ID-ONLY-TEST"},
            debug_data={"password": "FAKE-PASSWORD-ONLY-TEST"},
        )
        text = "\n".join(self.capture.messages)
        self.assertIn("idpcvs.peugeot.com/am/oauth2/access_token", text)
        for private in ("FAKE-CODE", "FAKE-APP", "FAKE-ACCESS", "FAKE-REFRESH",
                        "FAKE-ID", "FAKE-PASSWORD", "?", "Authorization"):
            self.assertNotIn(private, text)

    def test_refresh_endpoint_only_logs_public_path(self):
        endpoint = self.safe_endpoint(
            "https://someone:pass@idpcvs.peugeot.com/am/oauth2/access_token?"
            "grant_type=refresh_token&refresh_token=FAKE-REFRESH-ONLY-TEST#fragment")
        self.assertEqual(endpoint, "https://idpcvs.peugeot.com/am/oauth2/access_token")
        self.assertEqual(self.safe_endpoint("broken-url?token=FAKE-ONLY-TEST"), "<invalid-endpoint>")

    def test_http_failure_logs_never_log_raw_url_headers_response_or_exception(self):
        src = (ROOT / "custom_components" / "stellantis_vehicles" / "client" / "psa" / "client.py")
        tree = ast.parse(src.read_text(encoding="utf-8"))
        owner = next(c for c in tree.body if isinstance(c, ast.ClassDef)
                     and c.name == "StellantisBase")
        method = next(f for f in owner.body if isinstance(f, ast.AsyncFunctionDef)
                      and f.name == "make_http_request")
        unsafe = {"url", "headers", "params", "json_data", "data", "result", "e", "refresh_err"}
        found_log_calls = 0
        for call in ast.walk(method):
            if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                    and isinstance(call.func.value, ast.Name)
                    and call.func.value.id == "_LOGGER"):
                continue
            found_log_calls += 1
            for arg in call.args:
                self.assertFalse(isinstance(arg, ast.Name) and arg.id in unsafe,
                                 f"Unsafe raw log argument: {getattr(arg, 'id', '')}")
        self.assertGreaterEqual(found_log_calls, 4)
        self.assertNotIn("_LOGGER.exception", ast.get_source_segment(
            src.read_text(encoding="utf-8"), method))


if __name__ == "__main__":
    unittest.main()
