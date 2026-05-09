---
name: outline-deploy-do
description: Deploy an Outline VPN server (Shadowsocks-based proxy) to DigitalOcean. Use when the user asks to deploy, set up, install, or provision an Outline VPN or Outline proxy server on DigitalOcean. Guides through a structured interview (doctl auth, region, droplet size, name, SSH key, project, state directory), shows a confirmation summary, then executes the full deployment. Creates a local state directory with spec.json, a live deployment.md checklist, and management.json with the Outline Manager API URL and certificate.
---

# Deploy Outline VPN to DigitalOcean

Deploys an Outline VPN server to a DigitalOcean Droplet. Creates a
local state directory for tracking and recovery.

## Prerequisites

Check `doctl` is installed:

```bash
doctl version
```

If missing: https://docs.digitalocean.com/reference/doctl/how-to/install/

Check authentication:

```bash
doctl account get
```

If this fails (no authenticated context or expired token), run `doctl auth init` and follow the prompts.

---

## Interview Phase

Ask questions **one at a time** in the order below. Use `AskUserQuestion` with
selectable options wherever a fixed list is available; always include "Other" as
an option so the user can type a custom value. Record all answers for the
confirmation summary. Do not begin execution until the user confirms.

### 1. Region

```bash
doctl compute region list
```

Build an `AskUserQuestion` with one option per available region, labelled
`<slug> — <name>`. Recommend based on the user's location or stated audience:
- US East: `nyc1`, `nyc3`
- US West: `sfo3`
- Europe: `ams3`, `lon1`, `fra1`
- Asia Pacific: `sgp1`, `blr1`, `syd1`

Mark the most appropriate recommendation as the first option. Include "Other"
for an unlisted slug.

### 2. Droplet Size

```bash
doctl compute size list --format Slug,VCPUs,Memory,PriceMonthly --no-header
```

Build an `AskUserQuestion` with at least these options (prices from command output):
- `s-1vcpu-1gb` — 1 vCPU, 1 GB RAM, $6/mo (Recommended)
- `s-1vcpu-2gb` — 1 vCPU, 2 GB RAM, $12/mo
- `s-2vcpu-2gb` — 2 vCPU, 2 GB RAM, $18/mo

Include "Other" for a custom size slug.

### 3. Droplet Name

Ask with `AskUserQuestion`:
- `outline-server-<region>` (Recommended default)
- Other (custom name)

### 4. SSH Key

```bash
doctl compute ssh-key list
```

If keys exist, build an `AskUserQuestion` with one option per key, labelled
`<name> (<fingerprint>)`. Include "Other" to enter a fingerprint manually, and
an option to generate a new key:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/outline_do -N ""
doctl compute ssh-key import outline-key --public-key-file ~/.ssh/outline_do.pub
```

Record the selected key's fingerprint.
Also ask: "What is the local path to this private key?" (e.g. `~/.ssh/id_ed25519`)
Record as `<key-path>`.

For the new-key generation branch above, `<key-path>` is `~/.ssh/outline_do`.

### 5. DigitalOcean Project

```bash
doctl projects list
```

Build an `AskUserQuestion` with one option per existing project, labelled
`<name>`. Include an option "Create new 'Outline' project" and "Other" for a
custom project name. If "Create new" is selected:

```bash
doctl projects create --name Outline --purpose "VPN" --environment Production
```

Record the project name and project ID (both shown in `doctl projects list` output).

### 6. Local State Directory Root

Ask with `AskUserQuestion`:
- Current working directory (Recommended)
- Other (custom path)

The deployment will create: `<root>/<project-name>/<droplet-name>/`

Note: if the project name contains spaces, replace them with hyphens in the path (e.g. "My VPN" → `my-vpn`).

---

## Confirmation Summary

Show a summary before executing:

```
Deployment Summary
==================
Region:        <region>
Size:          <size>
Image:         ubuntu-22-04-x64
Droplet name:  <droplet-name>
SSH key:       <key-name> (<fingerprint>)
DO Project:    <project-name> (<project-id>)
State dir:     <root>/<project-name>/<droplet-name>/

Proceed? (yes/no)
```

Wait for explicit confirmation. Any answer other than `yes` cancels.

---

## Execution Phase

Execute steps in order. After each step, update `deployment.md`:
- `[/]` — step is in progress (set before starting the step)
- `[x]` — step completed successfully
- `[!]` — step failed (append error detail below the checklist)

### Step 1: Create Local State Directory

```bash
mkdir -p <root>/<project-name>/<droplet-name>
```

Write `spec.json`:

```json
{
  "project": "<project-name>",
  "droplet_name": "<droplet-name>",
  "region": "<region>",
  "size": "<size>",
  "image": "ubuntu-22-04-x64",
  "ssh_key_fingerprint": "<fingerprint>",
  "do_project_id": "<project-id>",
  "created_at": "<ISO 8601 timestamp>"
}
```

Write `deployment.md`:

```markdown
# Outline Deployment: <project-name>/<droplet-name>

## Spec
- Region: <region>
- Size: <size>
- SSH Key: <key-name> (<fingerprint>)
- Started: <ISO timestamp>

## Checklist
- [ ] Spec saved
- [ ] Droplet created
- [ ] Droplet IP assigned
- [ ] Assigned to DO project
- [ ] SSH connectivity verified
- [ ] install-started tag applied
- [ ] Outline installed
- [ ] Metrics agent installed
- [ ] Outline running
- [ ] apiUrl and certSha256 tags applied
- [ ] Management info saved
```

Mark `Spec saved` as `[x]` in `deployment.md`.

### Step 2: Create Droplet

Mark `Droplet created` as `[/]` in `deployment.md`.

```bash
doctl compute droplet create <droplet-name> \
  --region <region> \
  --size <size> \
  --image ubuntu-22-04-x64 \
  --ssh-keys <fingerprint> \
  --enable-ipv6 \
  --enable-agent \
  --tag-name shadowbox \
  --wait \
  --no-header \
  --format ID
```

Record the Droplet ID from output. Update `deployment.md`:
- `Droplet created (ID: <id>)` → `[x]`

Mark `Droplet IP assigned` as `[/]`. Poll every 5 seconds for up to 2 minutes until a non-empty public IP is returned:

```bash
doctl compute droplet get <droplet-id> --format PublicIPv4 --no-header
```

On timeout (no IP after 2 minutes): update `deployment.md` → `[!]`, append:
```
Error: Droplet did not receive a public IP within 2 minutes.
Check droplet status: doctl compute droplet get <droplet-id>
```
Stop and report to user.
Note: The Droplet is still running and billing has started. To destroy it: `doctl compute droplet delete <droplet-id>`

Update `deployment.md`: `Droplet IP assigned (<ip>)` → `[x]`

Mark `Assigned to DO project` as `[/]` in `deployment.md`.

Assign to DO project:

```bash
doctl projects resources assign <project-id> --resource=do:droplet:<droplet-id>
```

Update `deployment.md`: `Assigned to DO project` → `[x]`

### Step 3: Verify SSH Connectivity

Mark `SSH connectivity verified` as `[/]` in `deployment.md`.

Fetch and store the Droplet's host key. Retry every 10 seconds for up to 2 minutes:

```bash
ssh-keyscan -H <ip> >> ~/.ssh/known_hosts
```

On timeout (ssh-keyscan keeps failing after 2 minutes): update `deployment.md` → `[!]`, append:
```
Error: SSH port did not open within 2 minutes.
Check that port 22 is open: doctl compute firewall list
Try manually: ssh-keyscan <ip>
```
Stop and report to user.
Note: The Droplet is still running and billing has started. To destroy it: `doctl compute droplet delete <droplet-id>`

Then verify connectivity:

```bash
ssh -o ConnectTimeout=5 -i <key-path> root@<ip> "echo ok"
```

On success (output is `ok`): update `deployment.md` → `[x]`

On failure: update `deployment.md` → `[!]`, append the SSH error, stop and report.
Note: The Droplet is still running and billing has started. To destroy it: `doctl compute droplet delete <droplet-id>`

### Step 4: Apply install-started Tag

Mark `install-started tag applied` as `[/]` in `deployment.md`.

See `references/tagging.md` for hex encoding and doctl commands.

```bash
HEX=$(echo -n "true" | xxd -p -c 255)
TAG="kv:install-started:${HEX}"
doctl compute tag create "${TAG}"
doctl compute droplet tag <droplet-id> --tag-name "${TAG}"
```

Update `deployment.md` → `[x]`

### Step 5: Run Outline Installer

Mark `Outline installed` as `[/]` in `deployment.md`.

```bash
ssh -i <key-path> root@<ip> \
  "bash <(curl -sSL https://raw.githubusercontent.com/OutlineFoundation/outline-apps/master/server_manager/install_scripts/install_server.sh)" \
  2>&1
```

Capture the full output. On success the output contains a line like:

```
{"apiUrl":"https://1.2.3.4:12345/AbCdEfGhIjK","certSha256":"abc123..."}
```

Parse `apiUrl` and `certSha256` from the captured output:

```bash
JSON=$(echo "${INSTALLER_OUTPUT}" | grep -o '{"apiUrl":"[^"]*","certSha256":"[^"]*"}')
API_URL=$(echo "${JSON}" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['apiUrl'])")
CERT=$(echo "${JSON}" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['certSha256'])")
```

(When running via SSH tool call, substitute the tool's captured output for `${INSTALLER_OUTPUT}`.)

On non-zero exit: update `deployment.md` → `[!]`, append the last error lines,
apply `kv:install-error` tag (see `references/tagging.md`), stop and report.
Note: The Droplet is still running and billing has started. To destroy it: `doctl compute droplet delete <droplet-id>`

On success: update `deployment.md` → `[x]`

### Step 6: Install Metrics Agent

Mark `Metrics agent installed` as `[/]` in `deployment.md`.

```bash
ssh -i <key-path> root@<ip> \
  "curl -sSL https://repos.insights.digitalocean.com/install.sh | bash"
```

On success: update `deployment.md` → `[x]`

On failure: update `deployment.md` → `[!]`, append the error, stop and report.
Note: The Droplet is still running and billing has started. To destroy it: `doctl compute droplet delete <droplet-id>`

### Step 7: Verify Outline Running

Mark `Outline running` as `[/]` in `deployment.md`.

```bash
curl -sk "<apiUrl>/access-keys"
```

Expected: HTTP 200 with JSON body.

On success: update `deployment.md` → `[x]`

On failure: update `deployment.md` → `[!]`, append the curl error, stop and report.
Note: The Droplet is still running and billing has started. To destroy it: `doctl compute droplet delete <droplet-id>`

### Step 8: Apply apiUrl and certSha256 Tags

Mark `apiUrl and certSha256 tags applied` as `[/]` in `deployment.md`.

Apply `kv:apiUrl` (hex-encode the URL string):

```bash
HEX=$(echo -n "${API_URL}" | xxd -p -c 255)
TAG="kv:apiUrl:${HEX}"
doctl compute tag create "${TAG}"
doctl compute droplet tag <droplet-id> --tag-name "${TAG}"
```

Apply `kv:certSha256` (already hex — use as-is, do NOT re-encode):

```bash
TAG="kv:certSha256:${CERT}"
doctl compute tag create "${TAG}"
doctl compute droplet tag <droplet-id> --tag-name "${TAG}"
```

Update `deployment.md` → `[x]`

### Step 9: Save Management Info

Mark `Management info saved` as `[/]` in `deployment.md`.

Write `management.json` in the state directory:

```json
{
  "api_url": "<apiUrl>",
  "cert_sha256": "<certSha256>",
  "droplet_ip": "<ip>",
  "droplet_id": <id>
}
```

Update `deployment.md`: `Management info saved` → `[x]`

### Step 9: Report to User

```
Deployment complete!

Management API URL : <apiUrl>
Certificate SHA256 : <certSha256>

To manage this server:
  1. Open Outline Manager — https://getoutline.org
  2. Click "Set up Outline anywhere"
  3. Paste the management API URL when prompted

State directory: <root>/<project-name>/<droplet-name>/
  spec.json        — deployment parameters
  deployment.md    — deployment log
  management.json  — management credentials (keep this safe)
```
