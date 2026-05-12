#!/usr/bin/env python3
"""Enumerate local SSH public keys and match them against DigitalOcean account keys.

Reads DigitalOcean account keys (JSON) from stdin and cross-references local keys
found in ~/.ssh by comparing the base64 public key material.

Outputs tab-separated lines:
<pubkey_path> \\t <fingerprint> \\t <do_name>
"""

import sys
import json
import os
import subprocess

def main():
    # Parse DigitalOcean SSH keys provided via stdin (piped from `do.sh list-keys` curl)
    try:
        do_keys = json.load(sys.stdin).get('ssh_keys', [])
    except Exception:
        do_keys = []

    # Index DO keys by their base64 key body for exact matching
    do_by_body = {}
    for k in do_keys:
        pub = k.get('public_key', '')
        parts = pub.split()
        if len(parts) > 1:
            do_by_body[parts[1]] = k

    # Scan local ~/.ssh directory for public keys
    ssh_dir = os.path.expanduser('~/.ssh')
    if os.path.isdir(ssh_dir):
        for fname in sorted(os.listdir(ssh_dir)):
            if fname.endswith('.pub'):
                pub_path = os.path.join(ssh_dir, fname)
                priv_path = pub_path[:-4]
                
                # Only consider public keys that have a corresponding private key
                if not os.path.isfile(priv_path):
                    continue
                
                try:
                    with open(pub_path, 'r') as f:
                        pub_content = f.read().strip()
                except Exception:
                    continue
                
                pub_parts = pub_content.split()
                if len(pub_parts) < 2:
                    continue
                body = pub_parts[1]
                
                # Check if this local public key exists in DigitalOcean account keys
                matched_do = do_by_body.get(body)
                if matched_do:
                    do_name = matched_do.get('name', '')
                    fp = matched_do.get('fingerprint', '')
                else:
                    do_name = ''
                    # Calculate local SHA256 fingerprint for keys not yet on DigitalOcean
                    try:
                        out = subprocess.check_output(
                            ['ssh-keygen', '-lf', pub_path],
                            stderr=subprocess.DEVNULL,
                            text=True
                        )
                        parts = out.split()
                        fp = parts[1] if len(parts) > 1 else ''
                    except Exception:
                        fp = ''
                
                print(f"{pub_path}\t{fp}\t{do_name}")

if __name__ == '__main__':
    main()
