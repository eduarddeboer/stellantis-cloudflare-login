"""Offline preflight tests, with synthetic data only."""
import unittest
from test_worker_oauth_client import module, FakeResponse, ENDPOINT, API_KEY

CONFIG = {"setup_protocol": 1, "allowed": True, "bindings": {"browser": True, "rate_limiter": True}}
REPORT = {"status": "ok", "login_form": True,
          "host_policy": {k: {"allowed": True} for k in ("navigation", "email", "password", "submit")},
          "input_readiness": {k: True for k in ("email_enabled", "email_editable", "password_enabled", "password_editable")}}

class SequenceSession:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []
    def post(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return next(self.responses)

class WorkerPreflightTests(unittest.IsolatedAsyncioTestCase):
    async def check(self, session, **override):
        args = dict(worker_url=ENDPOINT, api_key=API_KEY, authorize_url="https://example.invalid/authorize", confirmed=True)
        args.update(override)
        await module.check_worker_setup(session, **args)

    async def test_success_only_public_url_no_redirect(self):
        session = SequenceSession([FakeResponse(200, CONFIG), FakeResponse(200, REPORT)])
        await self.check(session)
        self.assertEqual([a[0] for a, _ in session.calls], [ENDPOINT+"validate", ENDPOINT+"login-page-check"])
        for _, kwargs in session.calls:
            self.assertEqual(set(kwargs["json"]), {"url"})
            self.assertFalse(kwargs["allow_redirects"])
            self.assertEqual(kwargs["headers"]["Authorization"], "Bearer "+API_KEY)

    async def test_rejections_stop_before_browser(self):
        for status, payload, reason in [
            (401, {"secret": "SYNTHETIC"}, "worker_key_rejected"),
            (403, {}, "worker_setup_blocked"), (302, {}, "worker_setup_failed"),
            (200, {"setup_protocol": 1, "allowed": False}, "worker_setup_host"),
            (200, {"allowed": True}, "worker_setup_version"),
            (200, {**CONFIG, "setup_protocol": True}, "worker_setup_version"),
            (200, {**CONFIG, "setup_protocol": 2}, "worker_setup_version"),
            (200, {**CONFIG, "bindings": {"browser": True, "rate_limiter": False}}, "worker_setup_bindings"),
        ]:
            session = SequenceSession([FakeResponse(status, payload)])
            with self.assertRaisesRegex(module.WorkerPreflightError, "^"+reason+"$"):
                await self.check(session)
            self.assertEqual(len(session.calls), 1)

    async def test_bad_browser_report_or_quota(self):
        for status, payload, reason in [
            (502, {"reason": "browser_limit"}, "worker_setup_quota"),
            (502, {"status": "host_policy_blocked"}, "worker_setup_host"),
            (200, {**REPORT, "host_policy": {}}, "worker_setup_host"),
            (200, {**REPORT, "input_readiness": {}}, "worker_setup_browser"),
            (200, {**REPORT, "login_form": False}, "worker_setup_browser"),
        ]:
            session = SequenceSession([FakeResponse(200, CONFIG), FakeResponse(status, payload)])
            with self.assertRaisesRegex(module.WorkerPreflightError, "^"+reason+"$"):
                await self.check(session)
            self.assertEqual(len(session.calls), 2)

    async def test_invalid_inputs_never_contact_worker(self):
        for override in ({"confirmed": False}, {"api_key": "short"}, {"worker_url": "https://example.invalid/"}):
            session = SequenceSession([])
            with self.assertRaises(module.WorkerPreflightError):
                await self.check(session, **override)
            self.assertEqual(session.calls, [])
