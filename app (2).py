"""Entry point for Robin on Streamlit Community Cloud.

packages.txt installs the `tor` package. This script keeps Tor alive, copies the
Gemini key out of the app's secrets into the environment Robin reads, checks the
access key, then hands over to Robin's own UI (ui.py).

Robin is unchanged: nothing here edits its pipeline, prompts or scraping.
"""

import os
import socket
import subprocess
import time
import traceback

import streamlit as st

ROOT = os.path.dirname(os.path.abspath(__file__))
TOR_PORT = 9050
KEY_NAMES = (
    "GOOGLE_API_KEY",
    "OPENROUTER_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "MISTRAL_API_KEY",
)


def _port_open(port, timeout=1):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def _secret(name):
    try:
        value = st.secrets.get(name)
    except Exception:
        value = None
    return str(value) if value else ""


def _spawn_tor():
    log = "/tmp/tor-notices.log"
    try:
        open(log, "w").close()
    except OSError:
        log = ""
    cmd = ["tor"] + (["--Log", "notice file " + log] if log else [])
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    except FileNotFoundError:
        return "tor binary missing", log
    for _ in range(120):
        if _port_open(TOR_PORT):
            return "started", log
        time.sleep(1)
    return "did not open port 9050", log


@st.cache_resource(show_spinner=False)
def _boot_tor():
    """First start of Tor for this container."""
    if _port_open(TOR_PORT):
        return "already listening"
    status, _log = _spawn_tor()
    return status


def ensure_tor():
    """Checked on every run, so a Tor that dies later is brought back."""
    _boot_tor()
    if _port_open(TOR_PORT):
        return "up"
    status, _log = _spawn_tor()
    return status


for _name in KEY_NAMES:
    _value = _secret(_name)
    if _value and not os.environ.get(_name):
        os.environ[_name] = _value

ACCESS_TOKEN = _secret("ACCESS_TOKEN")

if ACCESS_TOKEN:
    allowed = bool(st.session_state.get("access_ok")) or st.query_params.get("k") == ACCESS_TOKEN
    if not allowed:
        st.markdown("### Robin is private")
        with st.form("access_gate", clear_on_submit=False):
            entered = st.text_input("Access key", type="password")
            if st.form_submit_button("Open Robin"):
                if entered.strip() == ACCESS_TOKEN:
                    st.session_state["access_ok"] = True
                    st.rerun()
                else:
                    st.error("That access key is not right. Check for a trailing space.")
        st.stop()
    st.session_state["access_ok"] = True

ensure_tor()


@st.cache_resource(show_spinner=False)
def _warm_tor_circuits():
    """Build a circuit once per container so the first search is not the one
    that has to wait for Tor to come out of idle. Failures are ignored."""
    try:
        import requests
    except Exception:
        return "skipped"
    proxies = {"http": "socks5h://127.0.0.1:9050", "https": "socks5h://127.0.0.1:9050"}
    for url in ("https://check.torproject.org/api/ip", "https://duckduckgogg42xjoc72x3sjasowoarfbgcmvfimaftt6twagswzczad.onion/"):
        try:
            requests.get(url, proxies=proxies, timeout=25)
            return "warm"
        except Exception:
            continue
    return "cold"


_warm_tor_circuits()

import runpy  # noqa: E402

try:
    runpy.run_path(os.path.join(ROOT, "ui.py"), run_name="__main__")
except Exception:
    st.error("Robin hit an error during this run:")
    st.code(traceback.format_exc())
    raise
