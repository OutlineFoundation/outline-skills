#!/usr/bin/env python3
"""DigitalOcean API queries for the outline-deploy-do interview phase.

Adheres to SOLID principles and structured error handling using Object-Oriented design.
"""

import getpass
import os
import shutil
import subprocess
import sys

from api_client import DigitalOceanApiClient
from outline_error import OutlineError
from token_manager import TokenManager


class DoCommandHandler:
    """Executes DigitalOcean API interview phase commands."""

    def __init__(
        self, api_client: DigitalOceanApiClient, token_manager: TokenManager
    ):
        self.api = api_client
        self.token_manager = token_manager

    def store_token(self, args: list):
        if args:
            raise OutlineError(
                "Usage: do.py store-token\nDo not pass the token as a command-line argument; it will be read from stdin or a hidden prompt."
            )

        is_tty = sys.stdin.isatty()
        if is_tty and shutil.which("security"):
            self.token_manager.store_token_interactive()
            return

        token = ""
        if is_tty:
            try:
                token = getpass.getpass("DigitalOcean token: ").strip()
            except Exception as e:
                raise OutlineError(f"Cannot read token: {e}")
        else:
            token = sys.stdin.readline().strip()

        if not token:
            raise OutlineError("Cannot store an empty DigitalOcean token.")

        self.token_manager.store_token(token)

    def account_info(self, args: list):
        data = self.api.get("account")
        print(data["account"]["email"])

    def list_regions(self, args: list):
        data = self.api.get("regions?per_page=200")
        for r in data.get("regions", []):
            if r.get("available"):
                print(f"{r['slug']}\t{r['name']}")

    def list_sizes(self, args: list):
        region = args[0] if args else None
        data = self.api.get("sizes?per_page=200")
        for s in data.get("sizes", []):
            if s.get("available") and (
                not region or region in s.get("regions", [])
            ):
                print(
                    f"{s['slug']}\t{s['vcpus']}\t{s['memory']}\t{s['price_monthly']}"
                )

    def list_keys(self, args: list):
        data = self.api.get("account/keys?per_page=200")
        do_keys = data.get("ssh_keys", [])

        do_by_body = {}
        for k in do_keys:
            pub = k.get("public_key", "")
            parts = pub.split()
            if len(parts) > 1:
                do_by_body[parts[1]] = k

        ssh_dir = os.path.expanduser("~/.ssh")
        if os.path.isdir(ssh_dir):
            for fname in sorted(os.listdir(ssh_dir)):
                if fname.endswith(".pub"):
                    pub_path = os.path.join(ssh_dir, fname)
                    priv_path = pub_path[:-4]

                    if not os.path.isfile(priv_path):
                        continue

                    try:
                        with open(pub_path, "r") as f:
                            pub_content = f.read().strip()
                    except Exception:
                        continue

                    pub_parts = pub_content.split()
                    if len(pub_parts) < 2:
                        continue
                    body = pub_parts[1]

                    matched_do = do_by_body.get(body)
                    if matched_do:
                        do_name = matched_do.get("name", "")
                        fp = matched_do.get("fingerprint", "")
                    else:
                        do_name = ""
                        try:
                            out = subprocess.check_output(
                                ["ssh-keygen", "-lf", pub_path],
                                stderr=subprocess.DEVNULL,
                                text=True,
                            )
                            parts = out.split()
                            fp = parts[1] if len(parts) > 1 else ""
                        except Exception:
                            fp = ""

                    print(f"{pub_path}\t{fp}\t{do_name}")

    def import_key(self, args: list):
        if len(args) < 2:
            raise OutlineError("Usage: do.py import-key <name> <pubkey-file>")

        name = args[0]
        pubfile = args[1]

        try:
            with open(pubfile, "r") as f:
                pub = f.read().strip()
        except Exception as e:
            raise OutlineError(f"Failed to read public key file: {e}")

        res = self.api.post(
            "account/keys",
            {"name": name, "public_key": pub},
            catch_errors=True,
        )

        if res and "ssh_key" in res:
            print(res["ssh_key"]["fingerprint"])
        else:
            data = self.api.get("account/keys?per_page=200")
            fp = ""
            pub_parts = pub.split()
            for x in data.get("ssh_keys", []):
                x_pub_parts = x.get("public_key", "").split()
                if (
                    x.get("name") == name
                    or x.get("public_key") == pub
                    or (
                        len(x_pub_parts) > 1
                        and len(pub_parts) > 1
                        and x_pub_parts[1] == pub_parts[1]
                    )
                ):
                    fp = x.get("fingerprint", "")
                    break
            print(fp)

    def list_projects(self, args: list):
        data = self.api.get("projects?per_page=200")
        for p in data.get("projects", []):
            print(f"{p['id']}\t{p['name']}")

    def create_project(self, args: list):
        if not args:
            raise OutlineError("Usage: do.py create-project <name>")

        name = args[0]
        res = self.api.post(
            "projects",
            {"name": name, "purpose": "VPN", "environment": "Production"},
        )
        p = res["project"]
        print(f"{p['id']}\t{p['name']}")


class DoCli:
    """Parses CLI arguments and dispatches to DoCommandHandler."""

    def __init__(self, handler: DoCommandHandler):
        self.handler = handler

    def usage(self):
        sys.stderr.write("Usage: do.py <subcommand> [args...]\n")
        sys.stderr.write("Subcommands:\n")
        sys.stderr.write(
            "  store-token               read token from stdin or hidden prompt and save it\n"
        )
        sys.stderr.write(
            "  account-info              verify auth, print account email\n"
        )
        sys.stderr.write(
            "  list-regions              print available regions (slug, name)\n"
        )
        sys.stderr.write(
            "  list-sizes [<region>]     print available sizes for region (slug, vcpus, memory, price)\n"
        )
        sys.stderr.write(
            "  list-keys                 print local SSH keys (pub, fingerprint, do_name)\n"
        )
        sys.stderr.write(
            "  import-key <name> <file>  import public key, print fingerprint\n"
        )
        sys.stderr.write(
            "  list-projects             print projects (id, name)\n"
        )
        sys.stderr.write(
            "  create-project <name>     create project, print id and name\n"
        )
        sys.exit(1)

    def run(self, argv: list):
        if len(argv) < 2:
            self.usage()

        cmd = argv[1]
        args = argv[2:]

        dispatch = {
            "store-token": self.handler.store_token,
            "account-info": self.handler.account_info,
            "list-regions": self.handler.list_regions,
            "list-sizes": self.handler.list_sizes,
            "list-keys": self.handler.list_keys,
            "import-key": self.handler.import_key,
            "list-projects": self.handler.list_projects,
            "create-project": self.handler.create_project,
        }

        if cmd not in dispatch:
            self.usage()

        try:
            dispatch[cmd](args)
        except OutlineError as e:
            sys.stderr.write(f"Error: {e}\n")
            sys.exit(1)
        except Exception as e:
            sys.stderr.write(f"Unexpected error: {e}\n")
            sys.exit(1)


def main():
    token_manager = TokenManager()
    api_client = DigitalOceanApiClient(token_manager)
    handler = DoCommandHandler(api_client, token_manager)
    cli = DoCli(handler)
    cli.run(sys.argv)


if __name__ == "__main__":
    main()
