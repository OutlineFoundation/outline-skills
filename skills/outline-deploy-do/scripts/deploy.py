#!/usr/bin/env python3
"""Deploys an Outline VPN server to a DigitalOcean Droplet.

Adheres to SOLID principles and structured error handling using Object-Oriented design.
Eliminates global variables and separates concerns into focused service classes.
"""

import argparse
import datetime
import json
import os
import re
import ssl
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from api_client import DigitalOceanApiClient
from outline_error import OutlineError
from ssh_helper import SshError, SshHelper
from token_manager import TokenManager


class DeploymentError(OutlineError):
    """Raised when a deployment step fails."""

    pass


class DeploymentConfig:
    """Encapsulates validated deployment parameters."""

    def __init__(
        self,
        name: str,
        region: str,
        size: str,
        ssh_fingerprint: str,
        ssh_key_path: str,
        project_id: str,
        state_dir: str,
        image: str = "docker-20-04",
    ):
        self.name = name
        self.region = region
        self.size = size
        self.ssh_fingerprint = ssh_fingerprint
        self.ssh_key_path = ssh_key_path
        self.project_id = project_id
        self.state_dir = state_dir
        self.image = image

    @classmethod
    def from_args(cls, args: argparse.Namespace):
        return cls(
            name=args.name,
            region=args.region,
            size=args.size,
            ssh_fingerprint=args.ssh_fingerprint,
            ssh_key_path=args.ssh_key_path,
            project_id=args.project_id,
            state_dir=args.state_dir,
        )


class StateStorage:
    """Manages persistence of deployment specifications, runtime state, credentials, and logs."""

    def __init__(self, state_dir: str):
        self.state_dir = state_dir
        self.spec_path = os.path.join(state_dir, "spec.json")
        self.state_path = os.path.join(state_dir, "state.json")
        self.log_path = os.path.join(state_dir, "deployment.md")
        self.mgmt_path = os.path.join(state_dir, "management.json")

    def log(self, msg: str):
        timestamp = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        line = f"[{timestamp}] {msg}\n"
        sys.stdout.write(line)
        sys.stdout.flush()
        with open(self.log_path, "a") as f:
            f.write(line)

    def get_state(self, key: str) -> str:
        if not os.path.isfile(self.state_path):
            return ""
        try:
            with open(self.state_path, "r") as f:
                data = json.load(f)
                return str(data.get(key, ""))
        except Exception:
            return ""

    def set_state(self, key: str, value: str):
        data = {}
        if os.path.isfile(self.state_path):
            try:
                with open(self.state_path, "r") as f:
                    data = json.load(f)
            except Exception:
                pass
        data[key] = value
        with open(self.state_path, "w") as f:
            json.dump(data, f, indent=2)

    def init_directory(self, spec_data: dict):
        os.makedirs(self.state_dir, exist_ok=True)
        if not os.path.isfile(self.spec_path):
            with open(self.spec_path, "w") as f:
                json.dump(spec_data, f, indent=2)
        if not os.path.isfile(self.state_path):
            with open(self.state_path, "w") as f:
                f.write("{}\n")

    def save_management_json(self, data: dict):
        if not os.path.isfile(self.mgmt_path):
            with open(self.mgmt_path, "w") as f:
                json.dump(data, f, indent=2)


class TagManager:
    """Manages DigitalOcean resource tagging."""

    def __init__(self, api_client: DigitalOceanApiClient):
        self.api = api_client

    def apply_tag(
        self,
        key: str,
        hex_value: str,
        resource_id: str,
        resource_type: str = "droplet",
    ):
        tag = f"kv:{key}:{hex_value}"
        tag_enc = urllib.parse.quote(tag, safe="")

        self.api.post(
            "tags",
            {"name": tag},
            catch_errors=True,
        )
        self.api.post(
            f"tags/{tag_enc}/resources",
            {
                "resources": [
                    {
                        "resource_id": str(resource_id),
                        "resource_type": resource_type,
                    }
                ]
            },
            catch_errors=True,
        )


class DeploymentWorkflow:
    """Orchestrates the idempotent deployment of Outline on DigitalOcean."""

    def __init__(
        self,
        config: DeploymentConfig,
        storage: StateStorage,
        api_client: DigitalOceanApiClient,
        ssh: SshHelper,
        tag_manager: TagManager,
    ):
        self.config = config
        self.storage = storage
        self.api = api_client
        self.ssh = ssh
        self.tags = tag_manager

        self.droplet_id = self.storage.get_state("droplet_id")
        self.droplet_ip = self.storage.get_state("droplet_ip")
        self.api_url = self.storage.get_state("api_url")
        self.cert_sha256 = self.storage.get_state("cert_sha256")

    def destroy_hint(self):
        if self.droplet_id:
            sys.stderr.write(
                "Note: the Droplet is still running and billing has started.\n"
            )
            sys.stderr.write(
                f"To destroy: curl -sf -X DELETE https://api.digitalocean.com/v2/droplets/{self.droplet_id} -H 'Authorization: Bearer $DIGITALOCEAN_TOKEN'\n"
            )

    def execute(self):
        try:
            self._step1_init()
            self._step2_create_droplet()
            self._step3_wait_for_ip()
            self._step4_ssh_keyscan()
            self._step5_verify_ssh()
            self._step6_install_started_tag()
            self._step7_run_installer()
            self._step8_install_metrics_agent()
            self._step9_verify_outline()
            self._step10_apply_management_tags()
            self._step11_save_management_json()
            self._report()
        except OutlineError as e:
            self.storage.log(f"FAILED: {e}")
            self.destroy_hint()
            sys.stderr.write(f"\nDeployment Error: {e}\n")
            sys.exit(1)
        except Exception as e:
            self.storage.log(f"FAILED: Unexpected error: {e}")
            self.destroy_hint()
            sys.stderr.write(f"\nUnexpected Error: {e}\n")
            sys.exit(1)

    def _step1_init(self):
        spec_data = {
            "droplet_name": self.config.name,
            "region": self.config.region,
            "size": self.config.size,
            "image": self.config.image,
            "ssh_key_fingerprint": self.config.ssh_fingerprint,
            "project_id": self.config.project_id,
            "created_at": datetime.datetime.utcnow().strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            ),
        }
        self.storage.init_directory(spec_data)
        self.storage.log(f"=== Outline Deployment: {self.config.name} ===")
        self.storage.log(
            f"Project: https://cloud.digitalocean.com/projects/{self.config.project_id}"
        )
        self.storage.log("Spec saved")

    def _step2_create_droplet(self):
        if self.droplet_id:
            return

        self.storage.log("Creating droplet...")
        payload = {
            "name": self.config.name,
            "region": self.config.region,
            "size": self.config.size,
            "image": self.config.image,
            "ssh_keys": [self.config.ssh_fingerprint],
            "ipv6": True,
            "monitoring": True,
            "tags": ["shadowbox"],
            "project_id": self.config.project_id,
        }

        try:
            res = self.api.post("droplets", data=payload)
        except Exception as e:
            raise DeploymentError(f"Failed to create DigitalOcean droplet: {e}")

        self.droplet_id = str(res["droplet"]["id"])
        self.storage.set_state("droplet_id", self.droplet_id)
        self.storage.log(
            f"Droplet created (ID: {self.droplet_id}) — https://cloud.digitalocean.com/droplets/{self.droplet_id}"
        )

    def _step3_wait_for_ip(self):
        if self.droplet_ip:
            return

        self.storage.log("Waiting for IP (up to 2 minutes)...")
        for _ in range(24):
            res = self.api.get(
                f"droplets/{self.droplet_id}",
                catch_errors=True,
            )
            if res and "droplet" in res:
                nets = res["droplet"].get("networks", {}).get("v4", [])
                pubs = [
                    n["ip_address"] for n in nets if n.get("type") == "public"
                ]
                if pubs:
                    self.droplet_ip = pubs[0]
                    break
            time.sleep(5)

        if not self.droplet_ip:
            raise DeploymentError(
                f"Droplet {self.droplet_id} did not receive a public IP within 2 minutes."
            )

        self.storage.set_state("droplet_ip", self.droplet_ip)
        self.storage.log(f"IP assigned: {self.droplet_ip}")

    def _step4_ssh_keyscan(self):
        self.storage.log("Fetching host key (up to 2 minutes)...")
        try:
            self.ssh.keyscan(self.droplet_ip)
        except SshError as e:
            raise DeploymentError(str(e))
        self.storage.log("Host key fetched")

    def _step5_verify_ssh(self):
        self.storage.log("Verifying SSH connectivity...")
        try:
            self.ssh.verify_connection(self.droplet_ip)
        except SshError as e:
            raise DeploymentError(str(e))
        self.storage.log("SSH verified")

    def _step6_install_started_tag(self):
        self.storage.log("Applying install-started tag...")
        self.tags.apply_tag(
            "install-started", "true".encode("utf-8").hex(), self.droplet_id
        )
        self.storage.log("Tag applied: install-started")

    def _step7_run_installer(self):
        if self.api_url:
            return

        self.storage.log("Running Outline installer (~2 minutes)...")
        installer_cmd = "bash <(curl -sSL https://raw.githubusercontent.com/OutlineFoundation/outline-apps/master/server_manager/install_scripts/install_server.sh)"
        proc = self.ssh.run_command(self.droplet_ip, installer_cmd)
        installer_output = proc.stdout

        if proc.returncode != 0:
            msg = f"INSTALL_SCRIPT_FAILED: {proc.returncode}"
            self.tags.apply_tag(
                "install-error", msg.encode("utf-8").hex(), self.droplet_id
            )
            raise DeploymentError(
                f"Outline installer exited with status {proc.returncode}.\nOutput:\n{installer_output}"
            )

        match = re.search(
            r'{"apiUrl":"[^"]*","certSha256":"[^"]*"}', installer_output
        )
        if not match:
            raise DeploymentError(
                "Installer succeeded but management JSON not found in output."
            )

        data = json.loads(match.group(0))
        self.api_url = data["apiUrl"]
        self.cert_sha256 = data["certSha256"]

        self.storage.set_state("api_url", self.api_url)
        self.storage.set_state("cert_sha256", self.cert_sha256)
        self.storage.log("Outline installed")

    def _step8_install_metrics_agent(self):
        self.storage.log("Installing metrics agent...")
        proc = self.ssh.run_command(
            self.droplet_ip,
            "curl -sSL https://repos.insights.digitalocean.com/install.sh | bash",
        )
        if proc.returncode != 0:
            self.storage.log(
                "Warning: metrics agent installation failed (non-fatal)"
            )
        self.storage.log("Metrics agent installed")

    def _step9_verify_outline(self):
        self.storage.log("Verifying Outline API...")
        try:
            req = urllib.request.Request(f"{self.api_url}/access-keys")
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with urllib.request.urlopen(req, context=ctx, timeout=10) as resp:
                resp.read()
        except Exception as e:
            raise DeploymentError(
                f"Outline API not responding at {self.api_url}: {e}"
            )
        self.storage.log("Outline API verified")

    def _step10_apply_management_tags(self):
        self.storage.log("Applying management tags...")
        self.tags.apply_tag(
            "apiUrl", self.api_url.encode("utf-8").hex(), self.droplet_id
        )
        self.tags.apply_tag("certSha256", self.cert_sha256, self.droplet_id)
        self.storage.log("Management tags applied")

    def _step11_save_management_json(self):
        mgmt = {
            "api_url": self.api_url,
            "cert_sha256": self.cert_sha256,
            "droplet_ip": self.droplet_ip,
            "droplet_id": int(self.droplet_id),
        }
        self.storage.save_management_json(mgmt)
        self.storage.log("Management info saved")

    def _report(self):
        print("\nDeployment complete!\n")
        print(f"Management API URL : {self.api_url}")
        print(f"Certificate SHA256 : {self.cert_sha256}\n")
        print("To manage this server:")
        print("  1. Open Outline Manager — https://getoutline.org")
        print("  2. Click 'Set up Outline anywhere'")
        print("  3. Paste the management API URL when prompted\n")
        print(f"State directory: {self.config.state_dir}")
        print("  spec.json        — deployment parameters")
        print("  state.json       — runtime state (for recovery)")
        print("  deployment.md    — deployment log")
        print("  management.json  — management credentials (keep this safe)")


def main():
    parser = argparse.ArgumentParser(
        description="Deploys an Outline VPN server to a DigitalOcean Droplet."
    )
    parser.add_argument("--name", required=True, help="Droplet name")
    parser.add_argument("--region", required=True, help="Region slug")
    parser.add_argument("--size", required=True, help="Droplet size slug")
    parser.add_argument(
        "--ssh-fingerprint", required=True, help="SSH key fingerprint"
    )
    parser.add_argument(
        "--ssh-key-path", required=True, help="SSH private key path"
    )
    parser.add_argument(
        "--project-id", required=True, help="DigitalOcean project ID"
    )
    parser.add_argument(
        "--state-dir", required=True, help="Local state directory path"
    )

    parsed_args = parser.parse_args()

    token_manager = TokenManager()
    api_client = DigitalOceanApiClient(token_manager)

    config = DeploymentConfig.from_args(parsed_args)
    storage = StateStorage(config.state_dir)
    ssh = SshHelper(config.ssh_key_path)
    tag_manager = TagManager(api_client)

    workflow = DeploymentWorkflow(
        config, storage, api_client, ssh, tag_manager
    )
    workflow.execute()


if __name__ == "__main__":
    main()
