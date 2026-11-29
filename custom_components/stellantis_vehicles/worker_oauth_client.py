"""Explicitly trusted, self-hosted Cloudflare Workers OAuth login client.

Never logs credentials, OAuth codes, request/response bodies or redirects.
Only self-hosted *.workers.dev endpoints (one worker + one account label)
are supported in this experimental beta; custom domains are intentionally off.
"""
from __future__ import annotations

import asyncio
import logging
import re
from urllib.parse import urlsplit


class WorkerOAuthError(Exception):
    """Only fixed non-sensitive errors are emitted from this module."""


class WorkerOAuthKeyRejected(WorkerOAuthError):
    """The authenticated Worker endpoint returned HTTP 401."""


_LOGGER = logging.getLogger(__name__)
_SAFE_STAGES = frozenset({
    "browser_launch", "browser_context", "browser_page", "login_navigation",
    "login_email_field", "login_email_host", "login_email_fill", "login_email_readiness",
    "login_password_field", "login_password_host", "login_password_fill", "login_password_readiness",
    "login_submit", "consent_submit", "oauth_callback",
})
_SAFE_REASONS = frozenset({"browser_limit", "timeout", "browser_error"})


def safe_worker_failure(status: int, payload: object) -> str:
    """Only fixed vocabulary; never include an arbitrary Worker response."""
    label = f"HTTP {status}" if status in (400, 401, 403, 429, 500, 502, 503, 504) else "unexpected HTTP status"
    if status == 502 and isinstance(payload, dict):
        stage, reason = payload.get("stage"), payload.get("reason")
        if isinstance(stage, str) and stage in _SAFE_STAGES and isinstance(reason, str) and reason in _SAFE_REASONS:
            label += f"; stage={stage}; reason={reason}"
    return label


_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


def normalized_worker_url(value: str) -> str | None:
    """Return canonical HTTPS workers.dev root or None; never echo an input URL.

    A workers.dev name must be NAME.ACCOUNT.workers.dev. Explicit host consent
    is handled in the HA config flow. DNS ownership is not provable here.
    """
    if not isinstance(value, str) or not value or value != value.strip():
        return None
    try:
        u = urlsplit(value)
        if (u.scheme != "https" or u.username is not None or
                u.password is not None or u.query or u.fragment or
                u.path not in ("", "/") or u.port not in (None, 443)):
            return None
        hostname = u.hostname
    except (ValueError, TypeError):
        return None
    if not hostname or not hostname.isascii():
        return None
    parts = hostname.lower().split(".")
    if len(parts) != 4 or parts[-2:] != ["workers", "dev"]:
        return None
    if not all(_LABEL.fullmatch(p) for p in parts[:2]):
        return None
    return "https://" + ".".join(parts) + "/"


def is_workers_dev_url(value: str) -> bool:
    """Also detect malformed Workers URLs; prevent silent legacy fallback."""
    if not isinstance(value, str):
        return False
    try:
        host = urlsplit(value).hostname
    except ValueError:
        return False
    return bool(host and (host == "workers.dev" or host.endswith(".workers.dev")))


async def get_code_from_worker(
    session, *, email: str, password: str, authorize_url: str,
    api_key: str, worker_url: str, confirmed: bool,
) -> str:
    """One credential-bearing POST to the explicitly confirmed Worker.

    Do not use the generic Stellantis HTTP client: its legacy error/debug path
    can log sensitive request context and may treat Worker 401 as token expiry.
    """
    endpoint = normalized_worker_url(worker_url)
    if endpoint is None:
        raise WorkerOAuthError("Only an HTTPS NAME.ACCOUNT.workers.dev root URL is supported")
    if not confirmed:
        raise WorkerOAuthError("Confirm that this Worker belongs to your Cloudflare account")
    if not all(isinstance(x, str) and x for x in (email, password, authorize_url, api_key)):
        raise WorkerOAuthError("Missing OAuth Worker parameters")
    if len(api_key) < 24 or len(api_key) > 2048 or any(c.isspace() for c in api_key):
        raise WorkerOAuthError("Invalid OAuth Worker API key")
    try:
        async with asyncio.timeout(240):
            async with session.post(
                endpoint,
                json={"url": authorize_url, "email": email, "password": password},
                headers={"Authorization": "Bearer " + api_key,
                         "Accept": "application/json"},
                allow_redirects=False,
            ) as response:
                if response.status == 401:
                    _LOGGER.warning("Worker OAuth request failed: HTTP 401")
                    raise WorkerOAuthKeyRejected("Worker API key rejected (HTTP 401)")
                if response.status != 200:
                    payload = None
                    if response.status == 502:
                        try:
                            payload = await response.json()
                        except Exception:
                            pass
                    detail = safe_worker_failure(response.status, payload)
                    _LOGGER.warning("Worker OAuth request failed: %s", detail)
                    raise WorkerOAuthError("Worker authentication request failed: " + detail)
                data = await response.json()
                if not isinstance(data, dict):
                    raise WorkerOAuthError("Invalid OAuth Worker response")
                code = data.get("code")
                if not isinstance(code, str) or not (1 <= len(code) <= 4096):
                    raise WorkerOAuthError("Invalid OAuth Worker response")
                return code
    except WorkerOAuthError:
        raise
    except asyncio.TimeoutError:
        _LOGGER.warning("Worker OAuth request timed out")
        raise WorkerOAuthError("OAuth Worker communication timed out") from None
    except Exception:
        _LOGGER.warning("Worker OAuth communication or response failed")
        raise WorkerOAuthError("OAuth Worker communication failed") from None


class WorkerPreflightError(WorkerOAuthError):
    """Fixed, non-sensitive translation key for setup failures."""


def valid_worker_key(api_key: object) -> bool:
    return (isinstance(api_key, str) and 24 <= len(api_key) <= 2048
            and not any(c.isspace() for c in api_key))


async def check_worker_setup(session, *, worker_url: str, api_key: str,
                             authorize_url: str, confirmed: bool) -> None:
    """Check own Worker without vehicle credentials, redirects or raw error text."""
    endpoint = normalized_worker_url(worker_url)
    if endpoint is None:
        raise WorkerPreflightError("invalid_worker_url")
    if confirmed is not True:
        raise WorkerPreflightError("worker_owner_confirmation_required")
    if not valid_worker_key(api_key):
        raise WorkerPreflightError("worker_key_required")
    headers = {"Authorization": "Bearer " + api_key, "Accept": "application/json",
               "User-Agent": "stellantis-ha-setup/1.0"}

    async def request(path):
        async with session.post(endpoint + path, json={"url": authorize_url},
                                headers=headers, allow_redirects=False) as response:
            if response.status == 401:
                raise WorkerPreflightError("worker_key_rejected")
            if response.status == 429:
                raise WorkerPreflightError("worker_setup_quota")
            if response.status == 403:
                raise WorkerPreflightError("worker_setup_blocked")
            if response.status not in (200, 502):
                raise WorkerPreflightError("worker_setup_failed")
            payload = await response.json()
            if not isinstance(payload, dict):
                raise WorkerPreflightError("worker_setup_failed")
            if response.status == 502:
                if payload.get("reason") == "browser_limit":
                    raise WorkerPreflightError("worker_setup_quota")
                if payload.get("status") == "host_policy_blocked":
                    raise WorkerPreflightError("worker_setup_host")
                raise WorkerPreflightError("worker_setup_browser")
            return payload

    try:
        async with asyncio.timeout(110):
            config = await request("validate")
            if type(config.get("setup_protocol")) is not int or config["setup_protocol"] != 1:
                raise WorkerPreflightError("worker_setup_version")
            if config.get("allowed") is not True:
                raise WorkerPreflightError("worker_setup_host")
            bindings = config.get("bindings")
            if not isinstance(bindings, dict):
                raise WorkerPreflightError("worker_setup_version")
            if bindings.get("browser") is not True or bindings.get("rate_limiter") is not True:
                raise WorkerPreflightError("worker_setup_bindings")
            report = await request("login-page-check")
            if report.get("status") != "ok" or report.get("login_form") is not True:
                raise WorkerPreflightError("worker_setup_browser")
            policy = report.get("host_policy")
            if not isinstance(policy, dict) or not all(
                isinstance(policy.get(k), dict) and policy[k].get("allowed") is True
                for k in ("navigation", "email", "password", "submit")
            ):
                raise WorkerPreflightError("worker_setup_host")
            readiness = report.get("input_readiness")
            if not isinstance(readiness, dict) or not all(
                readiness.get(k) is True for k in
                ("email_enabled", "email_editable", "password_enabled", "password_editable")
            ):
                raise WorkerPreflightError("worker_setup_browser")
    except WorkerPreflightError:
        raise
    except Exception:
        raise WorkerPreflightError("worker_setup_failed") from None
