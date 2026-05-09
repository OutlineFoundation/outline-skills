# Design: DigitalOcean Deploy Skill for Outline VPN

**Date:** 2026-05-09  
**Status:** Approved

## Overview

A guided skill that deploys an Outline VPN server (Shadowsocks-based) onto a DigitalOcean Droplet using `doctl`. The agent interviews the user, shows a confirmation summary, then executes the full deployment. Every deployment creates a local state directory that serves as both an audit trail and a recovery artifact.

## Approach: Linear Interview → Execute

Chosen over phase-based (checkpoints between phases) and script-generation approaches.

**Why:** Outline VPN deployments are short (< 5 minutes), the steps are sequential with no branching, and the local state directory (`deployment.md` checklist) provides the recovery story if something fails. Phase checkpoints would add interruptions without meaningful benefit for a process this size. Script generation would reduce the agent's ability to react to runtime errors dynamically.

## Skill File Structure

```
skills/
└── digitalocean-deploy/
    ├── SKILL.md          # Workflow instructions for the agent
    ├── DESIGN.md         # Design rationale (per repo convention)
    └── references/
        └── tagging.md    # DO kv-tag encoding conventions
```

## Local State Directory

Created at `<root>/<project>/<droplet-name>/` before any remote operations. `<root>` defaults to the current working directory and is asked in the interview phase.

```
<project>/<droplet-name>/
├── spec.json          # Interview answers captured before any doctl calls
├── deployment.md      # Live checklist, updated as each step completes or fails
└── management.json    # Written on success: apiUrl, certSha256, droplet IP and ID
```

**`spec.json` schema:**
```json
{
  "project": "my-project",
  "droplet_name": "outline-server",
  "region": "nyc3",
  "size": "s-1vcpu-1gb",
  "image": "ubuntu-22-04-x64",
  "ssh_key_fingerprint": "ab:cd:ef:...",
  "do_project_id": "uuid",
  "created_at": "2026-05-09T17:30:00Z"
}
```

**`deployment.md` format:**
```markdown
# Outline Deployment: my-project/outline-server

## Spec
- Region: nyc3
- Size: s-1vcpu-1gb
- SSH Key: my-key (ab:cd:...)
- Started: 2026-05-09T17:30:00Z

## Checklist
- [x] Spec saved
- [x] Droplet created (ID: 123456789)
- [x] Droplet IP assigned (1.2.3.4)
- [x] SSH connectivity verified
- [x] install-started tag applied
- [/] Outline installed
- [ ] Outline running
- [ ] apiUrl and certSha256 tags applied
- [ ] Management info saved
```

Step states: `[x]` done, `[/]` in progress, `[ ]` pending, `[!]` failed.
A failed step has an error note appended below the checklist.

**`management.json` schema:**
```json
{
  "api_url": "https://1.2.3.4:12345/AbCdEfGhIjK",
  "cert_sha256": "abc123...",
  "droplet_ip": "1.2.3.4",
  "droplet_id": 123456789
}
```

## Interview Phase

The agent asks these questions in order before touching anything:

1. **doctl auth** — verify `doctl auth list`; prompt `doctl auth init` if not authenticated
2. **Region** — `doctl compute region list`; recommend based on user's stated geography (e.g. `nyc3` US East, `sfo3` US West, `ams3` Europe, `sgp1` Asia)
3. **Droplet size** — recommend `s-1vcpu-1gb`; alternatives: `s-1vcpu-2gb`, `s-2vcpu-2gb`
4. **Droplet name** — default: `outline-server`
5. **SSH key** — `doctl compute ssh-key list`; offer to generate (`ssh-keygen -t ed25519`) and upload (`doctl compute ssh-key import`) if none exist
6. **DO Project** — `doctl projects list`; recommend creating a new project named `Outline`
7. **Local state directory root** — default: current working directory; deployment creates `<root>/<project>/<droplet-name>/`

After all answers, the agent shows a full confirmation summary and waits for go/no-go.

## Execution Phase

Steps run in order; `deployment.md` is updated after each:

1. Create local directory and write `spec.json`; initialize `deployment.md` with all boxes unchecked
2. Create Droplet via `doctl compute droplet create --wait`; poll `doctl compute droplet get` every 5 seconds until a public IP is returned; assign to DO project via `doctl projects resources assign`
3. Verify SSH connectivity: `ssh -o StrictHostKeyChecking=no -o ConnectTimeout=5 root@<ip> "echo ok"`, retry every 10 seconds for up to 2 minutes
4. Apply `kv:install-started` tag via `doctl`
5. Run the generic Outline installer over SSH (capture stdout):
   ```
   ssh root@<ip> "bash <(curl -sSL https://raw.githubusercontent.com/OutlineFoundation/outline-apps/master/server_manager/install_scripts/install_server.sh)"
   ```
   On success, stdout contains a JSON line of the form:
   ```
   {"apiUrl":"https://1.2.3.4:12345/AbCdEfGhIjK","certSha256":"abc123..."}
   ```
   Parse with `grep -o '{"apiUrl":.*}'` then `python3 -c "import sys,json; ..."`
6. Verify Outline is running: `curl -sk --pinnedpubkey "sha256//<certSha256>" "<apiUrl>/access-keys"` → expect HTTP 200
7. Apply `kv:apiUrl` and `kv:certSha256` tags via `doctl`
8. Write `management.json`; mark final checklist item done
9. Report to user: print `apiUrl` and instruct them to paste into Outline Manager

On failure: mark the failed checklist item `[!]`, append error detail to `deployment.md`, tell user what failed and how to recover.

## DigitalOcean Tagging

Outline Manager identifies existing servers by reading `kv:*` tags on Droplets. The tag format uses hex-encoded values because DO tags only allow `[A-Za-z0-9:_-]`.

Tags applied:

| Tag | When | Value |
|-----|------|-------|
| `kv:install-started` | Before installer runs | hex("true") |
| `kv:apiUrl` | After successful install | hex(apiUrl string) |
| `kv:certSha256` | After successful install | raw hex (already encoded) |
| `kv:install-error` | On install failure | hex("INSTALL_SCRIPT_FAILED: <exit_code>") |

**Why tagged from outside (via doctl) rather than from inside the server:**  
The legacy `do_install_server.sh` stores the DO access token on the server and calls the DO API from inside. Our skill controls `doctl` locally, so tagging from outside is simpler, avoids token exposure on the server, and is easier to audit.

See `references/tagging.md` for hex encoding details and full tag schema.

## Installer Script

Generic Outline installer (not the DO-specific legacy script):
```
https://raw.githubusercontent.com/OutlineFoundation/outline-apps/master/server_manager/install_scripts/install_server.sh
```

The DO-specific script (`do_install_server.sh`) is not used because: it requires the DO token on the server, contains Sentry error reporting we don't need, and handles tagging internally (which we handle externally for cleaner separation).
