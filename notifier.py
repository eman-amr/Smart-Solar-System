"""
notifier.py - Telegram alerts for the Smart Solar System

notify() returns one of: "sent", "failed", "off", "cooldown".
On "failed", notifier.last_error holds Telegram's own reason
(e.g. "Forbidden: bot can't initiate conversation with a user").
"""
import time

import requests
import streamlit as st

COOLDOWN = 60          # seconds between automatic (non-forced) alerts
TIMEOUT = (3, 5)       # (connect, read) seconds, keeps the dashboard responsive

_last_sent = 0.0
last_error = ""


def _credentials():
    try:
        tg = st.secrets["telegram"]
        token = str(tg["token"]).strip()
        chat_id = str(tg["chat_id"]).strip()
        return (token, chat_id) if token and chat_id else (None, None)
    except Exception:
        return None, None


def _send(token, chat_id, text):
    """Send one message. Returns True on success, otherwise sets last_error."""
    global last_error
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data={"chat_id": chat_id, "text": text},
            timeout=TIMEOUT,
        )
        try:
            data = resp.json()
        except ValueError:
            data = {}

        if resp.ok and data.get("ok"):
            last_error = ""
            print("[Telegram] message delivered")
            return True

        last_error = data.get("description") or f"HTTP {resp.status_code}"

    except requests.Timeout:
        last_error = "timeout: can't reach api.telegram.org (internet / VPN?)"
    except requests.ConnectionError:
        last_error = "no connection to api.telegram.org (internet / VPN?)"
    except requests.RequestException as e:
        last_error = str(e)[:150]

    print(f"[Telegram] FAILED: {last_error}")
    return False


def notify(text, force=False):
    """Send a Telegram message and report what really happened."""
    global _last_sent

    token, chat_id = _credentials()
    if not token:
        return "off"

    if not force and time.time() - _last_sent < COOLDOWN:
        return "cooldown"

    if not _send(token, chat_id, text):
        return "failed"

    # Only automatic alerts start the cooldown, so a forced custom alert
    # never blocks the EMERGENCY alert that follows it.
    if not force:
        _last_sent = time.time()
    return "sent"
