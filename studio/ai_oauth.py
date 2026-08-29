"""Browser sign-in popups for every coding AI CrossForge can use."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import time
import uuid
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx

from studio.ai_catalog import provider_spec
from studio.ai_key_assist import key_assist_for
from studio.app_paths import cursor_auth_path

CURSOR_WEBSITE = "https://cursor.com"
CURSOR_API = "https://api2.cursor.sh"

_SESSIONS: dict[str, "LoginSession"] = {}


@dataclass
class LoginSession:
    provider: str
    login_url: str
    created: float = field(default_factory=time.time)
    uuid: str = ""
    verifier: str = ""
    access_token: str = ""
    api_key: str = ""
    email: str = ""
    status: str = "pending"  # pending | ok | error
    error: str = ""
    keys_url: str = ""
    needs_key: bool = False


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _cursor_handshake() -> tuple[str, str, str]:
    verifier = _b64url(os.urandom(32))
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    login_id = str(uuid.uuid4())
    query = urlencode(
        {
            "challenge": challenge,
            "uuid": login_id,
            "mode": "login",
            "redirectTarget": "sdk",
        }
    )
    login_url = f"{CURSOR_WEBSITE}/loginDeepControl?{query}"
    return login_id, verifier, login_url


def open_login_popup(url: str, parent: object | None = None) -> bool:
    """Open sign-in URL via desktop portal (works in strict snaps)."""
    if not url:
        return False
    if parent is not None:
        try:
            import gi

            gi.require_version("Gtk", "3.0")
            gi.require_version("Gdk", "3.0")
            from gi.repository import Gdk, Gtk

            Gtk.show_uri_on_window(parent, url, Gdk.CURRENT_TIME)
            return True
        except Exception:
            pass
    if shutil.which("xdg-open"):
        try:
            subprocess.Popen(
                ["xdg-open", url],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return True
        except OSError:
            pass
    chromium = next(
        (
            name
            for name in ("chromium", "chromium-browser", "google-chrome", "brave-browser")
            if shutil.which(name)
        ),
        None,
    )
    if chromium:
        try:
            subprocess.Popen(
                [chromium, f"--app={url}", "--window-size=480,720", "--new-window"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return True
        except OSError:
            pass
    if shutil.which("firefox"):
        try:
            subprocess.Popen(
                ["firefox", "--new-window", url],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return True
        except OSError:
            pass
    try:
        return webbrowser.open(url)
    except Exception:
        return False


def existing_cursor_sdk_key() -> str:
    path = cursor_auth_path()
    legacy = Path.home() / ".cursor" / "sdk" / "auth.json"
    for candidate in (path, legacy):
        if not candidate.is_file():
            continue
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        key = str(data.get("apiKey") or data.get("api_key") or "").strip()
        exp = data.get("apiKeyExpiresAtMs") or data.get("expiresAtMs") or 0
        if exp and float(exp) < time.time() * 1000:
            continue
        return key
    return ""


def existing_key_for(provider: str) -> str:
    spec = provider_spec(provider) or {}
    for name in spec.get("env_keys") or ():
        val = os.environ.get(name, "").strip()
        if val:
            return val
    if provider == "cursor":
        return existing_cursor_sdk_key()
    if provider == "anthropic":
        return os.environ.get("ANTHROPIC_API_KEY", "").strip()
    return ""


def existing_anthropic_key() -> str:
    return existing_key_for("anthropic")


def start_browser_login(provider: str, *, open_browser: bool = True) -> dict[str, Any]:
    pid = provider.lower().strip()
    spec = provider_spec(pid)
    if not spec:
        return {"status": "error", "output": f"Unknown provider: {provider}."}
    _purge_sessions()
    session_id = str(uuid.uuid4())
    cached = existing_key_for(pid)

    if pid == "cursor":
        if cached:
            sess = LoginSession(provider="cursor", login_url="", api_key=cached, status="ok")
            _SESSIONS[session_id] = sess
            return {
                "status": "ok",
                "already_signed_in": True,
                "provider": "cursor",
                "session_id": session_id,
                "login_url": "",
                "message": "Using your existing Cursor sign-in.",
            }
        login_id, verifier, login_url = _cursor_handshake()
        _SESSIONS[session_id] = LoginSession(
            provider="cursor",
            login_url=login_url,
            uuid=login_id,
            verifier=verifier,
        )
        if open_browser:
            open_login_popup(login_url)
        return {
            "status": "pending",
            "provider": "cursor",
            "session_id": session_id,
            "login_url": login_url,
            "needs_console_key": False,
            "detected_key": False,
            "kind": spec["kind"],
            "message": "Sign in with Google, GitHub, or email in the Cursor window.",
        }

    login_url = spec.get("login_url") or spec.get("keys_url") or ""
    needs_key = bool(spec.get("needs_key")) and not bool(cached)
    _SESSIONS[session_id] = LoginSession(
        provider=pid,
        login_url=login_url,
        api_key=cached,
        keys_url=spec.get("keys_url") or "",
        needs_key=needs_key,
        status="ok" if cached and spec["kind"] == "api" else "pending",
    )
    if open_browser and login_url:
        open_login_popup(login_url)

    if spec["kind"] == "agent":
        message = (
            f"Sign in to {spec['label'].replace('Continue with ', '')} in the popup. "
            "When you're in, click Continue — CrossForge will hand that assistant the project prompt."
        )
    elif spec["kind"] == "local":
        message = spec["hint"]
    elif cached:
        message = "You're already signed in on this machine. Click Continue to connect."
    else:
        message = (
            f"Sign in with Google, GitHub, Apple, or email in the "
            f"{spec['label'].replace('Continue with ', '')} window — same as their app."
        )
        if needs_key:
            message += (
                " Next we’ll open their API keys page and walk you through pasting the key."
            )

    assist = key_assist_for(pid) if needs_key else None
    return {
        "status": "ok" if cached and spec["kind"] == "api" else "pending",
        "already_signed_in": bool(cached),
        "provider": pid,
        "session_id": session_id,
        "login_url": login_url,
        "keys_url": spec.get("keys_url") or "",
        "needs_console_key": needs_key,
        "detected_key": bool(cached),
        "kind": spec["kind"],
        "message": message,
        "key_assist": assist,
    }


async def poll_browser_login(session_id: str) -> dict[str, Any]:
    sess = _SESSIONS.get(session_id)
    if not sess:
        return {"status": "error", "output": "Login session expired. Start again."}
    if sess.status == "ok":
        return {
            "status": "ok",
            "provider": sess.provider,
            "api_key": sess.api_key or existing_key_for(sess.provider),
            "email": sess.email,
            "message": f"Signed in to {sess.provider}.",
        }
    if sess.status == "error":
        return {"status": "error", "output": sess.error}

    if sess.provider == "cursor":
        result = await _poll_cursor_once(sess)
        if result.get("status") == "ok":
            sess.status = "ok"
            sess.api_key = str(result.get("api_key") or "")
            sess.email = str(result.get("email") or "")
            _store_cursor_sdk_key(sess.api_key, sess.email)
            return {
                "status": "ok",
                "provider": "cursor",
                "api_key": sess.api_key,
                "email": sess.email,
                "message": "Signed in to Cursor.",
            }
        if result.get("status") == "error":
            sess.status = "error"
            sess.error = str(result.get("output") or "Cursor login failed")
            return result
        return {
            "status": "pending",
            "provider": "cursor",
            "login_url": sess.login_url,
            "message": "Waiting for Cursor sign-in…",
        }

    found = existing_key_for(sess.provider)
    if found:
        sess.status = "ok"
        sess.api_key = found
        return {
            "status": "ok",
            "provider": sess.provider,
            "api_key": found,
            "message": f"Signed in to {sess.provider}.",
        }
    return {
        "status": "pending",
        "provider": sess.provider,
        "login_url": sess.login_url,
        "keys_url": sess.keys_url,
        "needs_console_key": sess.needs_key,
        "message": "Finish signing in, then continue.",
    }


async def _poll_cursor_once(sess: LoginSession) -> dict[str, Any]:
    url = f"{CURSOR_API}/auth/poll"
    payload = {"uuid": sess.uuid, "verifier": sess.verifier}
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code == 404:
                resp = await client.get(
                    url, params={"uuid": sess.uuid, "verifier": sess.verifier}
                )
            if resp.status_code == 404:
                return {"status": "pending"}
            if resp.status_code >= 500:
                return {"status": "pending"}
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPStatusError:
        return {"status": "pending"}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "output": f"Cursor login poll failed: {exc}"}

    token = (
        data.get("accessToken")
        or data.get("access_token")
        or data.get("apiKey")
        or data.get("api_key")
        or ""
    )
    if not token:
        return {"status": "pending"}
    email = str(data.get("email") or data.get("userEmail") or "")
    return {"status": "ok", "api_key": str(token), "email": email}


def _store_cursor_sdk_key(api_key: str, email: str) -> None:
    path = cursor_auth_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "apiKey": api_key,
        "email": email,
        "apiKeyExpiresAtMs": int(time.time() * 1000) + 90 * 24 * 3600 * 1000,
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def _purge_sessions() -> None:
    now = time.time()
    dead = [sid for sid, sess in _SESSIONS.items() if now - sess.created > 20 * 60]
    for sid in dead:
        _SESSIONS.pop(sid, None)
