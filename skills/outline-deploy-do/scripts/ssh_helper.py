#!/usr/bin/env python3
"""SSH connectivity, keyscan, and remote execution service."""

import os
import subprocess
import time

from outline_error import OutlineError


class SshError(OutlineError):
    """Raised when SSH connection or remote execution fails."""

    pass


class SshHelper:
    """Manages SSH host key scanning, connectivity verification, and command execution."""

    def __init__(self, private_key_path: str):
        self.private_key_path = private_key_path

    def keyscan(
        self, ip: str, timeout_seconds: int = 120, retry_interval: int = 10
    ) -> str:
        for _ in range(timeout_seconds // retry_interval):
            proc = subprocess.run(
                ["ssh-keyscan", "-H", ip],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                known_hosts = os.path.expanduser("~/.ssh/known_hosts")
                os.makedirs(
                    os.path.dirname(known_hosts), mode=0o700, exist_ok=True
                )
                with open(known_hosts, "a") as f:
                    f.write(proc.stdout)
                return proc.stdout
            time.sleep(retry_interval)
        raise SshError("SSH port did not open within expected timeframe.")

    def verify_connection(self, ip: str, connect_timeout: int = 10):
        proc = subprocess.run(
            [
                "ssh",
                f"-oConnectTimeout={connect_timeout}",
                "-i",
                self.private_key_path,
                f"root@{ip}",
                "echo ok",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if proc.returncode != 0:
            raise SshError(f"SSH connectivity verification failed for {ip}.")

    def run_command(
        self, ip: str, command: str
    ) -> subprocess.CompletedProcess:
        full_cmd = f"ssh -i {self.private_key_path} root@{ip} '{command}'"
        return subprocess.run(
            full_cmd,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
