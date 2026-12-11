#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Vodafone Hotspot login helper, version 5.0.0.

Usage:
    vdf-login
    vdf-login --debug

The script discovers the captive-portal URL, extracts its SID, requests the
Vodafone session, submits the confirmed JSON login payload, and verifies
internet access. Secrets are never written to the log.
"""

import argparse
import datetime
import getpass
import http.cookiejar
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


VERSION = "5.0.0"
WLAN_INTERFACE = "wlan0"
VODAFONE_SSIDS = {"Vodafone Hotspot", "Vodafone Homespot"}
TUNNEL_READY_URL = "http://127.0.0.1:20241/ready"
TUNNEL_TIMEOUT = 3
NETWORK_ATTEMPTS = 3
SETTLE_SECONDS = 15
HTTP_ATTEMPTS = 3
HTTP_TIMEOUT = 15
RETRY_DELAY = 5
COMMAND_TIMEOUT = 3

TEST_URL = "http://neverssl.com/"
PORTAL_HOST = "hotspot.vodafone.de"
SESSION_PATH = "/api/v4/session"
LOGIN_PATH = "/api/v5/login"
LOG_FILE = "/var/log/vdf-login.log"

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Keep the first captive-portal redirect so its SID can be extracted."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class VdfLogin:
    def __init__(self, debug=False):
        self.debug = debug
        self.network = None
        self.last_portal_result = None
        self.tunnel_opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirectHandler()
        )
        self.cookie_jar = http.cookiejar.CookieJar()

        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookie_jar),
            NoRedirectHandler(),
        )
        self.follow_opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookie_jar)
        )

    def log(self, message, debug_only=False):
        if debug_only and not self.debug:
            return

        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{stamp}] {message}"
        print(line)

        try:
            with open(LOG_FILE, "a", encoding="utf-8") as log_file:
                log_file.write(line + "\n")
        except OSError:
            # Logging must not prevent a login attempt.
            pass

    @staticmethod
    def redact_url(url):
        """Return a URL safe for diagnostic output."""
        try:
            parsed = urllib.parse.urlsplit(url)
            query = urllib.parse.parse_qsl(
                parsed.query, keep_blank_values=True
            )
            safe_query = []
            for key, value in query:
                if key.lower() in {"sid", "session", "token", "code"}:
                    value = "***"
                safe_query.append((key, value))

            return urllib.parse.urlunsplit(
                (
                    parsed.scheme,
                    parsed.netloc,
                    parsed.path,
                    urllib.parse.urlencode(safe_query),
                    "",
                )
            )
        except Exception:
            return "<URL redacted>"

    def request(self, opener, request, timeout=15):
        try:
            with opener.open(request, timeout=timeout) as response:
                body = response.read()
                return response.status, response.url, body
        except urllib.error.HTTPError as exc:
            body = exc.read()
            return exc.code, exc.geturl(), body

    @staticmethod
    def safe_error(exc):
        """Describe failures without logging exception text, URLs or secrets."""
        if isinstance(exc, urllib.error.HTTPError):
            return f"HTTP {exc.code}"
        if isinstance(exc, urllib.error.URLError):
            reason = exc.reason
            if isinstance(reason, BaseException):
                return f"URLError ({VdfLogin.safe_error(reason)})"
            return "URLError (details suppressed)"
        if isinstance(exc, socket.gaierror):
            return f"DNS error (errno={exc.errno})"
        if isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)):
            return "Timeout"
        if isinstance(exc, OSError):
            return f"{type(exc).__name__} (errno={exc.errno})"
        return type(exc).__name__

    @staticmethod
    def command(*args):
        result = subprocess.run(
            args, capture_output=True, text=True, timeout=COMMAND_TIMEOUT,
            check=False,
        )
        if result.returncode != 0:
            return None
        return result.stdout.strip()

    def network_snapshot(self):
        """Read the current SSID and selected IPv4 route without sending packets."""
        try:
            ssid = self.command("iwgetid", WLAN_INTERFACE, "-r")
            if not ssid:
                return None
            if ssid not in VODAFONE_SSIDS:
                return (ssid, None, None)
            default_route = self.command(
                "ip", "-4", "route", "show", "default", "dev", WLAN_INTERFACE
            )
            if not default_route:
                return None
            raw_route = self.command("ip", "-j", "-4", "route", "get", "1.1.1.1")
            if not raw_route:
                return None
            route = json.loads(raw_route)[0]
            source = route.get("prefsrc") or route.get("src")
            if route.get("dev") != WLAN_INTERFACE or not source:
                return None
            return (ssid, source, route.get("gateway"))
        except (OSError, ValueError, IndexError, KeyError, TypeError,
                subprocess.TimeoutExpired) as exc:
            self.log(f"Network check failed: {self.safe_error(exc)}")
            return None

    def wait_for_network(self):
        for attempt in range(1, NETWORK_ATTEMPTS + 1):
            snapshot = self.network_snapshot()
            if snapshot is not None:
                return snapshot
            self.log(f"IPv4/WLAN not ready ({attempt}/{NETWORK_ATTEMPTS}).")
            if attempt < NETWORK_ATTEMPTS:
                time.sleep(RETRY_DELAY)
        return None

    def network_unchanged(self):
        if self.network_snapshot() == self.network:
            return True
        self.log("WLAN or IPv4 route changed; stopping current login attempt.")
        return False

    def tunnel_ready(self):
        """A ready tunnel is positive evidence, not an end-to-end service test."""
        try:
            with self.tunnel_opener.open(TUNNEL_READY_URL, timeout=TUNNEL_TIMEOUT) as response:
                data = json.loads(response.read(65536))
                connections = data.get("readyConnections")
                if (response.status == 200 and data.get("status") == 200
                        and type(connections) is int and connections > 0):
                    self.log(f"Cloudflare tunnel ready: {connections} connection(s).")
                    return True
                self.log("Cloudflare tunnel is not ready.")
        except urllib.error.HTTPError as exc:
            self.log(f"Cloudflare readiness: HTTP {exc.code}.")
        except Exception as exc:
            self.log(f"Cloudflare readiness unavailable: {self.safe_error(exc)}")
        return False

    def discover_with_retries(self):
        for attempt in range(1, HTTP_ATTEMPTS + 1):
            if not self.network_unchanged():
                return None
            self.log(f"Connectivity check attempt {attempt}/{HTTP_ATTEMPTS}.")
            result = self.find_portal()
            if not self.network_unchanged():
                return None
            if result is not None:
                return result
            # Only a missing response permits a tunnel-based fallback.
            # Never override an explicit HTTP redirect or unexpected HTTP status.
            if self.last_portal_result == "NETWORK_ERROR" and self.tunnel_ready():
                if self.network_unchanged():
                    return "ONLINE"
                return None
            if attempt < HTTP_ATTEMPTS:
                time.sleep(RETRY_DELAY)
        return None

    def find_portal(self):
        self.last_portal_result = "HTTP_RESPONSE"
        self.log(f"Checking internet access via {TEST_URL}")

        request = urllib.request.Request(
            TEST_URL,
            headers={"User-Agent": USER_AGENT},
        )

        try:
            with self.opener.open(request, timeout=HTTP_TIMEOUT) as response:
                if response.status == 200:
                    self.log("Internet access is already available.")
                    return "ONLINE"
                self.log(f"Unexpected connectivity-check status: HTTP {response.status}")
                return None

        except urllib.error.HTTPError as exc:
            if exc.code not in (301, 302, 303, 307, 308):
                self.log(f"Connectivity check returned HTTP {exc.code}.")
                return None

            location = exc.headers.get("Location")
            if not location:
                self.log("Captive-portal redirect did not include a Location header.")
                return None

        except Exception as exc:
            self.last_portal_result = "NETWORK_ERROR"
            self.log(f"Connectivity check failed: {self.safe_error(exc)}")
            return None

        portal_url = urllib.parse.urljoin(TEST_URL, location)
        parsed = urllib.parse.urlsplit(portal_url)

        if parsed.hostname != PORTAL_HOST:
            self.log(
                "Redirect does not point to the expected Vodafone portal: "
                + self.redact_url(portal_url)
            )
            return None

        self.log(
            "Captive portal detected: " + self.redact_url(portal_url),
            debug_only=True,
        )
        return portal_url

    def load_portal(self, portal_url):
        self.log("Loading Vodafone portal page...")

        request = urllib.request.Request(
            portal_url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )

        status, final_url, body = self.request(
            self.follow_opener, request, timeout=20
        )

        self.log(
            f"Portal page response: HTTP {status}; "
            f"final URL: {self.redact_url(final_url)}",
            debug_only=True,
        )

        if status != 200:
            self.log(f"Portal page could not be loaded (HTTP {status}).")
            return None

        return final_url

    def get_session(self, portal_url):
        parsed = urllib.parse.urlsplit(portal_url)
        query = urllib.parse.parse_qs(parsed.query)
        sid_values = query.get("sid", [])
        sid = sid_values[0] if sid_values else None

        api_url = f"{parsed.scheme}://{parsed.netloc}{SESSION_PATH}"
        if sid:
            api_url += "?" + urllib.parse.urlencode({"sid": sid})

        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/plain, */*",
            "Referer": portal_url,
        }

        request = urllib.request.Request(api_url, headers=headers, method="GET")

        self.log(
            "Requesting Vodafone session: " + self.redact_url(api_url),
            debug_only=True,
        )

        status, response_url, body = self.request(
            self.follow_opener, request, timeout=15
        )

        self.log(f"Session API response: HTTP {status}")

        if status != 200:
            self.log("Vodafone session request failed.")
            if self.debug:
                self.log(
                    f"Session response length: {len(body)} bytes",
                    debug_only=True,
                )
            return None

        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.log("Session API did not return valid JSON.")
            return None

        session_token = data.get("session")
        profiles = data.get("loginProfiles", {})

        if not session_token:
            self.log("Session response does not contain an API session token.")
            return None

        profile = profiles.get("4") or profiles.get(4)
        if not isinstance(profile, dict):
            self.log("Expected login profile 4 was not present.")
            return None

        access_type = profile.get("accessType")
        if access_type != "csc-community":
            self.log(
                "Unexpected accessType for profile 4: "
                + str(access_type)
            )
            return None

        self.log(
            "Session acquired; profile 4 / csc-community confirmed.",
            debug_only=True,
        )

        return {
            "sid": sid,
            "session": session_token,
            "portal_url": portal_url,
        }

    def submit_login(self, session_data, username, password):
        portal_url = session_data["portal_url"]
        sid = session_data["sid"]

        parsed = urllib.parse.urlsplit(portal_url)
        login_url = f"{parsed.scheme}://{parsed.netloc}{LOGIN_PATH}"

        if sid:
            login_url += "?" + urllib.parse.urlencode({"sid": sid})

        payload = {
            "loginProfile": 4,
            "username": username,
            "password": password,
            "accountType": "wifi",
            "session": session_data["session"],
            "accessType": "csc-community",
        }

        body = json.dumps(payload).encode("utf-8")
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json; charset=utf-8",
            "Origin": f"{parsed.scheme}://{parsed.netloc}",
            "Referer": portal_url,
        }

        request = urllib.request.Request(
            login_url,
            data=body,
            headers=headers,
            method="POST",
        )

        self.log(
            "Submitting Vodafone login request: "
            + self.redact_url(login_url),
            debug_only=True,
        )

        status, response_url, response_body = self.request(
            self.follow_opener, request, timeout=20
        )

        self.log(f"Login API response: HTTP {status}")

        if status != 200:
            self.log("Vodafone login request failed.")
            if self.debug:
                self.log(
                    f"Login response length: {len(response_body)} bytes",
                    debug_only=True,
                )
            return False

        try:
            result = json.loads(response_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.log("Login API returned HTTP 200 but not valid JSON.")
            return False

        if result.get("success") is False:
            error_code = result.get("errorCode", "unknown")
            self.log(f"Vodafone rejected the login (errorCode {error_code}).")
            return False

        self.log(
            "Login API accepted the request.",
            debug_only=True,
        )
        return True

    def verify_internet(self):
        self.log("Verifying internet access after login...")
        for attempt in range(1, HTTP_ATTEMPTS + 1):
            if not self.network_unchanged():
                return False
            self.log(f"Verification attempt {attempt}/{HTTP_ATTEMPTS}.")
            result = self.find_portal()
            if not self.network_unchanged():
                return False
            if result == "ONLINE":
                self.log("Internet access verified successfully.")
                return True
            if (result is None and self.last_portal_result == "NETWORK_ERROR"
                    and self.tunnel_ready() and self.network_unchanged()):
                self.log("Internet path verified via Cloudflare tunnel.")
                return True
            if attempt < HTTP_ATTEMPTS:
                time.sleep(RETRY_DELAY)
        self.log("Internet access could not be verified.")
        return False

    def run(self, username, password):
        self.log(f"Vodafone login helper v{VERSION} started.")
        self.network = self.wait_for_network()
        if self.network is None:
            self.log("NETWORK_UNAVAILABLE: no usable Vodafone WLAN/IPv4 route.")
            return 1

        ssid, source, _ = self.network
        if ssid not in VODAFONE_SSIDS:
            self.log("Non-Vodafone WLAN connected; no Vodafone login required.")
            return 0

        self.log(f"Connected to {ssid}; IPv4={source}.")
        # Connection age is not known here. Allow the route and tunnel to settle
        # once per invocation before trusting the local readiness endpoint.
        self.log(f"Waiting {SETTLE_SECONDS}s for network/tunnel recovery.")
        time.sleep(SETTLE_SECONDS)
        if not self.network_unchanged():
            return 1

        if self.tunnel_ready():
            if not self.network_unchanged():
                return 1
            self.log("ONLINE: existing Cloudflare connection; login skipped.")
            return 0

        self.log("TUNNEL_UNAVAILABLE: checking internet independently.")
        portal_url = self.discover_with_retries()
        if portal_url == "ONLINE":
            self.log("ONLINE: no Vodafone login required.")
            return 0
        if portal_url is None:
            self.log("NETWORK_UNAVAILABLE: no confirmed portal; login not attempted.")
            return 1

        self.log("CAPTIVE_PORTAL: Vodafone login required.")
        if not self.network_unchanged():
            return 1
        # Retain original redirect URL for SID and Referer. Establish cookies first.
        if not self.load_portal(portal_url):
            return 1
        if not self.network_unchanged():
            return 1
        session_data = self.get_session(portal_url)
        if not session_data or not self.network_unchanged():
            return 1

        # Submit only once per invocation. If the response is lost, the server
        # may already have accepted the login. Verify before returning failure.
        try:
            accepted = self.submit_login(session_data, username, password)
        except (OSError, urllib.error.URLError) as exc:
            self.log(f"Login response uncertain: {self.safe_error(exc)}")
            return 0 if self.verify_internet() else 1
        if not accepted:
            return 1
        return 0 if self.verify_internet() else 1


def main():
    parser = argparse.ArgumentParser(
        description="Automatically log in to a Vodafone hotspot."
    )
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable diagnostic messages (secrets are always redacted).",
    )
    args = parser.parse_args()

    app = VdfLogin(debug=args.debug)

    username = os.environ.get("VDF_USER") or input("Vodafone login name: ").strip()
    password = os.environ.get("VDF_PASS") or getpass.getpass(
        "Vodafone password: "
    )

    if not username or not password:
        app.log("Username or password is empty.")
        return 2

    try:
        return app.run(username, password)
    except KeyboardInterrupt:
        app.log("Login interrupted by user.")
        return 130
    except Exception as exc:
        # Do not print exception text: it may contain a URL with a SID.
        app.log(f"Unexpected error: {app.safe_error(exc)}")
        if args.debug:
            app.log("Unexpected error occurred; sensitive details suppressed.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
