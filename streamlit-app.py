"""Entry point for Robin on Streamlit Community Cloud.

packages.txt installs the `tor` package. This script starts Tor once per
container, copies the Gemini key out of the app's secrets into the environment
Robin reads, checks the access key, then hands over to Robin's own UI (ui.py).

Robin is unchanged: nothing here edits its pipeline, prompts or scraping.
"""

import os
import socket
import subprocess
import time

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


@st.cache_resource(show_spinner=False)
def ensure_tor():
    """Start Tor once per container and wait for its SOCKS port."""
    if _port_open(TOR_PORT):
        return "already listening"
    log = "/tmp/tor-notices.log"
    try:
        open(log, "w").close()
        subprocess.Popen(
            ["tor", "--Log", "notice file " + log],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
        )
    except FileNotFoundError:
        return "tor binary missing"
    for _ in range(120):
        if _port_open(TOR_PORT):
            break
        time.sleep(1)
    else:
        return "tor did not open port 9050"
    for _ in range(60):
        try:
            with open(log, encoding="utf-8", errors="replace") as fh:
                if "Bootstrapped 100%" in fh.read():
                    return "bootstrapped"
        except OSError:
            pass
        time.sleep(1)
    return "socks port open, bootstrap unconfirmed"


for _name in KEY_NAMES:
    _value = _secret(_name)
    if _value and not os.environ.get(_name):
        os.environ[_name] = _value

ACCESS_TOKEN = _secret("ACCESS_TOKEN")

if ACCESS_TOKEN:
    allowed = bool(st.session_state.get("access_ok")) or st.query_params.get("k") == ACCESS_TOKEN
    if not allowed:
        entered = st.text_input("Access key", type="password")
        if entered and entered == ACCESS_TOKEN:
            st.session_state["access_ok"] = True
            st.rerun()
        st.caption("Robin is private. Open the link you were given, or type the access key.")
        st.stop()
    st.session_state["access_ok"] = True

ensure_tor()

import runpy  # noqa: E402

runpy.run_path(os.path.join(ROOT, "ui.py"), run_name="__main__")
