#!/usr/bin/env python3
"""Token management service for DigitalOcean API authentication."""

import getpass
import os
import shutil
import subprocess
import sys

from outline_error import OutlineError


class TokenError(OutlineError):
    """Raised when DigitalOcean API token cannot be retrieved or stored."""

    pass


class TokenManager:
    """Manages retrieval and storage of DigitalOcean API tokens across providers."""

    KEYCHAIN_SERVICE = "outline-deploy-do"

    def get_user(self) -> str:
        """Get the current username."""
        return (
            os.environ.get("USER")
            or os.environ.get("USERNAME")
            or getpass.getuser()
        )

    def get_token(self) -> str:
        """Retrieve the DigitalOcean API token from the first available source."""
        token = os.environ.get("DIGITALOCEAN_TOKEN")
        if token:
            return token

        user = self.get_user()

        if shutil.which("security"):
            try:
                res = subprocess.run(
                    [
                        "security",
                        "find-generic-password",
                        "-s",
                        self.KEYCHAIN_SERVICE,
                        "-a",
                        user,
                        "-w",
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                )
                if res.returncode == 0 and res.stdout.strip():
                    return res.stdout.strip()
            except Exception:
                pass

        if shutil.which("secret-tool"):
            try:
                res = subprocess.run(
                    [
                        "secret-tool",
                        "lookup",
                        "service",
                        self.KEYCHAIN_SERVICE,
                        "username",
                        user,
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                )
                if res.returncode == 0 and res.stdout.strip():
                    return res.stdout.strip()
            except Exception:
                pass

        config_file = os.path.expanduser(f"~/.config/{self.KEYCHAIN_SERVICE}/token")
        if os.path.isfile(config_file):
            try:
                with open(config_file, "r") as f:
                    content = f.read().strip()
                    if content:
                        return content
            except Exception:
                pass

        raise TokenError("DigitalOcean token not found. Run: do.py store-token")

    def store_token_interactive(self) -> bool:
        """Store the token in macOS Keychain using security's own hidden prompt."""
        if shutil.which("security"):
            user = self.get_user()
            res = subprocess.run(
                [
                    "security",
                    "add-generic-password",
                    "-U",
                    "-s",
                    self.KEYCHAIN_SERVICE,
                    "-a",
                    user,
                    "-w",
                ]
            )
            if res.returncode == 0:
                print(
                    f"Token stored in macOS Keychain (service: {self.KEYCHAIN_SERVICE})"
                )
                return True
            return False

        raise TokenError("No interactive system keystore is available.")

    def store_token(self, token: str) -> bool:
        """Store the token in the best available non-macOS keystore, or config fallback."""
        if shutil.which("security"):
            raise TokenError(
                "Refusing to pass a token non-interactively to macOS Keychain.\nRun: do.py store-token"
            )
        elif shutil.which("secret-tool"):
            user = self.get_user()
            try:
                proc = subprocess.Popen(
                    [
                        "secret-tool",
                        "store",
                        f"--label=DigitalOcean Token ({self.KEYCHAIN_SERVICE})",
                        "service",
                        self.KEYCHAIN_SERVICE,
                        "username",
                        user,
                    ],
                    stdin=subprocess.PIPE,
                    text=True,
                )
                proc.communicate(input=token)
                if proc.returncode == 0:
                    print(
                        f"Token stored via secret-tool (service: {self.KEYCHAIN_SERVICE})"
                    )
                    return True
                raise TokenError("secret-tool exited with non-zero status.")
            except Exception as e:
                raise TokenError(f"Failed to store token with secret-tool: {e}")
        else:
            config_dir = os.path.expanduser(f"~/.config/{self.KEYCHAIN_SERVICE}")
            os.makedirs(config_dir, mode=0o700, exist_ok=True)
            config_file = os.path.join(config_dir, "token")
            with open(config_file, "w") as f:
                f.write(token)
            os.chmod(config_file, 0o600)
            print(f"Token stored in {config_file}")
            return True
