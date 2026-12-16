"""Adapt only the seven reviewed upstream 2026.12.1 test contracts.

Run on a disposable checkout, never modify the pinned baseline before its
original suite has run. No runtime source, secrets, or network calls here.
"""
import argparse
from pathlib import Path
import xml.etree.ElementTree as ET

EXPECTED = {
    ("tests.test_config_flow", "test_psa_flow_creates_an_entry_without_a_client_key"),
    *{
        ("tests.test_log_redaction", f"test_{name}[{mode}]")
        for name in ("failed_login_never_logs_the_credentials", "failed_otp_request_never_logs_the_code")
        for mode in ("config-flow", "anonymize-off", "anonymize-on")
    },
}


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Upstream test contract changed: {old[:100]!r}")
    return text.replace(old, new)


def adapt(root):
    path = root / "tests/test_config_flow.py"
    text = path.read_text()
    text = replace_once(
        text,
        '    with patch(f"{PSA_OAUTH}.get_oauth_code", AsyncMock(return_value={"code": "abc"})) as code, ' + chr(92) + '\n',
        '    with patch("custom_components.stellantis_vehicles.config_flow.check_worker_setup", AsyncMock()) as preflight, ' + chr(92) + '\n'
        '         patch(f"{PSA_OAUTH}.get_oauth_code", AsyncMock(return_value={"code": "abc"})) as code, ' + chr(92) + '\n',
    )
    text = replace_once(
        text,
        '        assert result["step_id"] == "oauth_remote"\n'
        '        result = await _configure(hass, result, {"email": "user@example.com", "password": "secret"})',
        '        assert result["step_id"] == "oauth_worker"\n'
        '        endpoint = "https://testworker.example.workers.dev/"\n'
        '        key = "test-only-key-abcdefghijklmnopqrstuvwxyz"\n'
        '        code.assert_not_awaited()\n'
        '        result = await _configure(hass, result, {"oauth_code_url": endpoint, '
        '"oauth_worker_api_key": key, "oauth_worker_trust_confirm": True})\n'
        '        preflight.assert_awaited_once()\n'
        '        assert preflight.await_args.kwargs["worker_url"] == endpoint\n'
        '        assert preflight.await_args.kwargs["api_key"] == key\n'
        '        assert preflight.await_args.kwargs["confirmed"] is True\n'
        '        code.assert_not_awaited()\n'
        '        assert result["step_id"] == "oauth_remote"\n'
        '        result = await _configure(hass, result, {"email": "user@example.com", "password": "secret"})\n'
        '        code.assert_awaited_once()\n'
        '        assert code.await_args.args[2] == endpoint\n'
        '        assert code.await_args.kwargs == {"worker_api_key": key, "worker_trust_confirm": True}',
    )
    text = replace_once(text, '    assert "client" not in data\n',
                        '    assert "client" not in data\n'
                        '    assert data["oauth_code_url"] == endpoint\n'
                        '    assert data["oauth_worker_api_key"] == key\n'
                        '    assert "password" not in data\n')
    path.write_text(text)

    path = root / "tests/test_log_redaction.py"
    text = path.read_text()
    text = replace_once(text, "import logging\n", "import logging\nfrom unittest.mock import patch\n")
    text = replace_once(text, "from custom_components.stellantis_vehicles.exceptions import CommunicationError\n",
                        "from custom_components.stellantis_vehicles.exceptions import CommunicationError\n"
                        "from custom_components.stellantis_vehicles.worker_oauth_client import WorkerOAuthError\n")
    text = replace_once(text, "    async def close(self): pass\n",
                        "    async def close(self): pass\n"
                        "    async def __aenter__(self): return self\n"
                        "    async def __aexit__(self, *exc): self.closed = True\n"
                        "    def post(self, *args, **kwargs):\n"
                        "        self.post_call = (args, kwargs)\n"
                        "        return _Resp()\n")
    text = replace_once(text,
                        '    with pytest.raises(CommunicationError):\n'
                        '        await oauth.get_oauth_code(EMAIL, PASSWORD, "https://worker.example")',
                        '    session = _Session()\n'
                        '    endpoint = "https://testworker.example.workers.dev/"\n'
                        '    key = "test-only-key-abcdefghijklmnopqrstuvwxyz"\n'
                        '    with patch("custom_components.stellantis_vehicles.client.psa.client.aiohttp.ClientSession", return_value=session):\n'
                        '        with pytest.raises(WorkerOAuthError) as error:\n'
                        '            await oauth.get_oauth_code(EMAIL, PASSWORD, endpoint, worker_api_key=key, worker_trust_confirm=True)\n'
                        '    assert session.closed\n'
                        '    args, kwargs = session.post_call\n'
                        '    assert args == (endpoint,)\n'
                        '    assert kwargs["allow_redirects"] is False\n'
                        '    assert kwargs["headers"]["Authorization"] == "Bearer " + key\n'
                        '    assert kwargs["json"]["email"] == EMAIL and kwargs["json"]["password"] == PASSWORD\n'
                        '    assert all(value not in str(error.value) for value in (EMAIL, PASSWORD, key))')
    text = replace_once(text, '    assert "failed with status 400" in text\n'
                        '    assert "\'url\': \'https://idpcvs.peugeot.com/am/oauth2/authorize\', \'email\': \'###\', \'password\': \'###\'" in text',
                        '    assert "Worker OAuth request failed: HTTP 400" in text\n'
                        '    assert "test-only-key-" not in text\n'
                        '    assert "Timeout 30000ms" not in text\n'
                        '    assert "authorize" not in text\n'
                        '    assert "password" not in text.lower()')
    text = replace_once(text, '    assert "json={\'grant_type\': \'password\', \'password\': \'###\'}" in text',
                        '    assert "HTTP POST https://otp.example failed with status 400" in text\n'
                        '    assert "grant_type" not in text and "password" not in text.lower()\n'
                        '    assert "Timeout 30000ms" not in text')
    path.write_text(text)


def results(path):
    cases = {}
    for case in ET.parse(path).iter("testcase"):
        node = (case.attrib["classname"], case.attrib["name"])
        if node in cases:
            raise ValueError(f"Duplicate test: {node}")
        cases[node] = next((x.tag for x in case if x.tag in {"failure", "error", "skipped"}), "pass")
    if not cases:
        raise ValueError(f"No tests in {path}")
    return cases


def verify(report):
    baseline, raw, adapted = [results(report / f"{name}.xml") for name in ("upstream", "candidate", "adapted")]
    if not baseline.keys() == raw.keys() == adapted.keys():
        raise ValueError("Test inventories differ")
    if set(baseline.values()) != {"pass"} or set(adapted.values()) != {"pass"}:
        raise ValueError("Baseline or adapted suite not entirely green")
    failures = {node for node, status in raw.items() if status != "pass"}
    if failures != EXPECTED or any(raw[node] != "failure" for node in failures):
        raise ValueError(f"Unreviewed raw differences: {failures ^ EXPECTED}")
    print(f"COMPATIBILITY PASS: {len(baseline)} baseline, {len(raw)-len(failures)} unchanged, "
          f"{len(failures)} reviewed contract differences, {len(adapted)} adapted pass")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["adapt", "verify"])
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    (adapt if args.mode == "adapt" else verify)(args.path)
