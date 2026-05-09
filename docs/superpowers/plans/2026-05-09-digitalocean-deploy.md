# DigitalOcean Deploy Skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create a skill that guides an AI agent through deploying an Outline VPN server to DigitalOcean, producing a local state directory with deployment tracking and management credentials.

**Architecture:** A single SKILL.md drives an interview → confirm → execute flow. A `references/tagging.md` file holds the DigitalOcean kv-tag encoding detail so SKILL.md stays lean. A DESIGN.md per-repo convention documents key decisions.

**Tech Stack:** doctl CLI, bash (ssh, xxd, curl, grep), DigitalOcean API (via doctl), Outline install_server.sh

---

## File Map

| File | Role |
|------|------|
| `skills/digitalocean-deploy/SKILL.md` | Main skill: interview phase, execution phase, error handling |
| `skills/digitalocean-deploy/DESIGN.md` | Per-repo-convention design rationale |
| `skills/digitalocean-deploy/references/tagging.md` | DO kv-tag hex encoding, doctl commands, installer output parsing |

---

### Task 1: Create Skill Directory Skeleton

**Files:**
- Create: `skills/digitalocean-deploy/SKILL.md`
- Create: `skills/digitalocean-deploy/DESIGN.md`
- Create: `skills/digitalocean-deploy/references/tagging.md`

- [ ] **Step 1: Create the directory structure**

```bash
mkdir -p /Users/fortuna/code/outline-skills/skills/digitalocean-deploy/references
```

Expected: no output, directories created.

- [ ] **Step 2: Create placeholder files**

Create `skills/digitalocean-deploy/SKILL.md` with content:

```markdown
---
name: digitalocean-deploy
description: placeholder
---

# placeholder
```

Create `skills/digitalocean-deploy/DESIGN.md` with content:

```markdown
# Design: digitalocean-deploy
placeholder
```

Create `skills/digitalocean-deploy/references/tagging.md` with content:

```markdown
# Tagging Reference
placeholder
```

- [ ] **Step 3: Verify structure**

```bash
find skills/digitalocean-deploy -type f
```

Expected output:
```
skills/digitalocean-deploy/SKILL.md
skills/digitalocean-deploy/DESIGN.md
skills/digitalocean-deploy/references/tagging.md
```

- [ ] **Step 4: Commit**

```bash
git add skills/
git commit -m "feat: scaffold digitalocean-deploy skill structure"
```

---

### Task 2: Write references/tagging.md

**Files:**
- Modify: `skills/digitalocean-deploy/references/tagging.md`

- [ ] **Step 1: Write the full tagging reference**

Replace `skills/digitalocean-deploy/references/tagging.md` with:

```markdown
# DigitalOcean Tag Encoding

Outline Manager discovers servers by reading `kv:*` tags on Droplets.
DigitalOcean tags only allow `[A-Za-z0-9:_-]`, so values are hex-encoded.

## Tag Format

`kv:<key>:<hex-encoded-value>`

## Hex Encoding

```bash
# Encode a value to hex
echo -n "your-value" | xxd -p -c 255

# Example: encode "true"
echo -n "true" | xxd -p -c 255
# Output: 74727565
```

## Tags Applied During Deployment

| Tag | Value | When |
|-----|-------|------|
| `kv:install-started` | hex("true") = `74727565` | Before installer runs |
| `kv:apiUrl` | hex(apiUrl string) | After successful install |
| `kv:certSha256` | certSha256 as-is (already hex) | After successful install |
| `kv:install-error` | hex("INSTALL_SCRIPT_FAILED: <exit_code>") | On install failure |

Note: `certSha256` is already a hex string — do NOT re-encode it. Use directly as the tag value.

## Applying Tags with doctl

```bash
# Step 1: create the tag in DO
doctl compute tag create "kv:<key>:<hex-value>"

# Step 2: apply the tag to the droplet
doctl compute droplet tag <droplet-id> --tag-name "kv:<key>:<hex-value>"
```

### Full Example: apply kv:install-started

```bash
HEX=$(echo -n "true" | xxd -p -c 255)
TAG="kv:install-started:${HEX}"
doctl compute tag create "${TAG}"
doctl compute droplet tag "${DROPLET_ID}" --tag-name "${TAG}"
```

### Full Example: apply kv:apiUrl

```bash
API_URL="https://1.2.3.4:12345/AbCdEfGhIjK"
HEX=$(echo -n "${API_URL}" | xxd -p -c 255)
TAG="kv:apiUrl:${HEX}"
doctl compute tag create "${TAG}"
doctl compute droplet tag "${DROPLET_ID}" --tag-name "${TAG}"
```

### Full Example: apply kv:certSha256 (no encoding)

```bash
CERT="abc123def456..."  # already hex from installer output
TAG="kv:certSha256:${CERT}"
doctl compute tag create "${TAG}"
doctl compute droplet tag "${DROPLET_ID}" --tag-name "${TAG}"
```

### Full Example: apply kv:install-error

```bash
MSG="INSTALL_SCRIPT_FAILED: 1"
HEX=$(echo -n "${MSG}" | xxd -p -c 255)
TAG="kv:install-error:${HEX}"
doctl compute tag create "${TAG}"
doctl compute droplet tag "${DROPLET_ID}" --tag-name "${TAG}"
```

## Parsing Installer Output

The Outline installer (`install_server.sh`) outputs the following to stdout on success:

```
CONGRATULATIONS! Your Outline server is up and running.

To manage your Outline server, please copy the following line (including curly
brackets) into Step 2 of the Outline Manager interface:

{"apiUrl":"https://1.2.3.4:12345/AbCdEfGhIjK","certSha256":"abc123..."}
```

Parse `apiUrl` and `certSha256` with grep and Python's json module:

```bash
# Extract the JSON line
JSON=$(echo "${INSTALLER_OUTPUT}" | grep -o '{"apiUrl":.*}')

# Extract fields
API_URL=$(echo "${JSON}" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['apiUrl'])")
CERT=$(echo "${JSON}" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['certSha256'])")
```
```

- [ ] **Step 2: Commit**

```bash
git add skills/digitalocean-deploy/references/tagging.md
git commit -m "feat: add DO tagging reference for digitalocean-deploy skill"
```

---

### Task 3: Write DESIGN.md

**Files:**
- Modify: `skills/digitalocean-deploy/DESIGN.md`

- [ ] **Step 1: Write the design rationale**

Replace `skills/digitalocean-deploy/DESIGN.md` with:

```markdown
# Design: digitalocean-deploy

## Purpose

Guided deployment of an Outline VPN server (Shadowsocks-based) to a DigitalOcean
Droplet. Handles doctl authentication, Droplet provisioning, SSH, Outline
installation, DO tagging, and management credential storage.

## Key Decisions

**Linear interview → execute:** All config gathered upfront, one confirmation, then
uninterrupted execution. The local state directory (deployment.md checklist)
provides recovery without interactive checkpoints.

**doctl for all DO operations:** Avoids storing the DO access token on the server.
Tagging is done from the agent's local environment, not from inside the server
(contrast: legacy `do_install_server.sh` which requires the token on the server).

**Generic installer, not DO-specific:** Uses `install_server.sh` (not
`do_install_server.sh`). The DO-specific script handles tagging internally and
requires the DO token on the server — both avoided here.

**Local state directory:** `<project>/<droplet-name>/` created before any remote
operations. Contains:
- `spec.json` — deployment parameters
- `deployment.md` — live checklist (`[ ]` pending, `[/]` in progress, `[x]` done, `[!]` failed)
- `management.json` — management credentials (written on success)

Enables recovery from partial failures without re-interviewing.

**kv: tag compatibility:** Outline Manager discovers servers via `kv:apiUrl` and
`kv:certSha256` tags. Values are hex-encoded (DO tag character restriction).
See `references/tagging.md` for encoding details and doctl commands.
```

- [ ] **Step 2: Commit**

```bash
git add skills/digitalocean-deploy/DESIGN.md
git commit -m "feat: add DESIGN.md for digitalocean-deploy skill"
```

---

### Task 4: Write SKILL.md

**Files:**
- Modify: `skills/digitalocean-deploy/SKILL.md`

This is the primary deliverable. Write it in full — no placeholders.

- [ ] **Step 1: Write SKILL.md**

Replace `skills/digitalocean-deploy/SKILL.md` with the full content below:

```markdown
---
name: digitalocean-deploy
description: Deploy an Outline VPN server (Shadowsocks-based proxy) to DigitalOcean. Use when the user asks to deploy, set up, install, or provision an Outline VPN or Outline proxy server on DigitalOcean. Guides through a structured interview (doctl auth, region, droplet size, name, SSH key, project, state directory), shows a confirmation summary, then executes the full deployment. Creates a local state directory with spec.json, a live deployment.md checklist, and management.json with the Outline Manager API URL and certificate.
---

# Deploy Outline VPN to DigitalOcean

Deploys an Outline VPN (Shadowsocks) server to a DigitalOcean Droplet. Creates a
local state directory for tracking and recovery.

## Prerequisites

Check `doctl` is installed:

```bash
doctl version
```

If missing: https://docs.digitalocean.com/reference/doctl/how-to/install/

Check authentication:

```bash
doctl auth list
```

If no authenticated context, run `doctl auth init` and follow the prompts.

---

## Interview Phase

Ask questions **one at a time** in the order below. Record all answers for the
confirmation summary. Do not begin execution until the user confirms.

### 1. Region

```bash
doctl compute region list
```

Show the list. Recommend based on the user's location or stated audience:
- US East: `nyc1`, `nyc3`
- US West: `sfo3`
- Europe: `ams3`, `lon1`, `fra1`
- Asia Pacific: `sgp1`, `blr1`, `syd1`

Ask which region to use.

### 2. Droplet Size

Recommend `s-1vcpu-1gb` (1 vCPU, 1 GB RAM — sufficient for most Outline
deployments). Offer alternatives if user wants more capacity:
- `s-1vcpu-2gb` — 1 vCPU, 2 GB RAM
- `s-2vcpu-2gb` — 2 vCPU, 2 GB RAM

Ask which size to use (or accept default).

### 3. Droplet Name

Default: `outline-server`

Ask for a name or accept the default.

### 4. SSH Key

```bash
doctl compute ssh-key list
```

If keys exist, show them and ask which to use (reference by fingerprint).

If no keys exist, offer to generate and upload one:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/outline_do -N ""
doctl compute ssh-key import outline-key --public-key-file ~/.ssh/outline_do.pub
```

Record the selected key's fingerprint.

### 5. DigitalOcean Project

```bash
doctl projects list
```

Ask which project to assign the Droplet to. Recommend creating a new project
to keep things organized:

```bash
doctl projects create --name Outline --purpose "VPN" --environment Production
```

Record the project ID (shown in `doctl projects list` output).

### 6. Local State Directory Root

Ask where to create the local state directory. Default: current working directory.

The deployment will create: `<root>/<project-name>/<droplet-name>/`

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
- [ ] SSH connectivity verified
- [ ] install-started tag applied
- [ ] Outline installed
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
  --wait \
  --no-header \
  --format ID
```

Record the Droplet ID from output. Update `deployment.md`:
- `Droplet created (ID: <id>)` → `[x]`

Mark `Droplet IP assigned` as `[/]`. Poll every 5 seconds until a public IP is
returned (may take 30-60 seconds after `--wait` returns):

```bash
doctl compute droplet get <droplet-id> --format PublicIPv4 --no-header
```

Update `deployment.md`: `Droplet IP assigned (<ip>)` → `[x]`

Assign to DO project:

```bash
doctl projects resources assign <project-id> --resource=do:droplet:<droplet-id>
```

### Step 3: Verify SSH Connectivity

Mark `SSH connectivity verified` as `[/]` in `deployment.md`.

Retry every 10 seconds for up to 2 minutes:

```bash
ssh -o StrictHostKeyChecking=no -o ConnectTimeout=5 \
    -i ~/.ssh/outline_do root@<ip> "echo ok"
```

(If the user selected an existing key, omit `-i` or use the appropriate key path.)

On success (output is `ok`): update `deployment.md` → `[x]`

On timeout: update `deployment.md` → `[!]`, append:
```
Error: SSH connection timed out after 2 minutes.
Check that port 22 is open: doctl compute firewall list
Try manually: ssh root@<ip>
```
Stop and report to user.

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
ssh -o StrictHostKeyChecking=no -i ~/.ssh/outline_do root@<ip> \
  "bash <(curl -sSL https://raw.githubusercontent.com/OutlineFoundation/outline-apps/master/server_manager/install_scripts/install_server.sh)" \
  2>&1
```

Capture the full output. On success the output contains a line like:

```
{"apiUrl":"https://1.2.3.4:12345/AbCdEfGhIjK","certSha256":"abc123..."}
```

Parse `apiUrl` and `certSha256` — see `references/tagging.md` for parsing commands.

On non-zero exit: update `deployment.md` → `[!]`, append the last error lines,
apply `kv:install-error` tag (see `references/tagging.md`), stop and report.

On success: update `deployment.md` → `[x]`

### Step 6: Verify Outline Running

Mark `Outline running` as `[/]` in `deployment.md`.

```bash
curl -sk --pinnedpubkey "sha256//<certSha256>" "<apiUrl>/access-keys"
```

Expected: HTTP 200 with JSON body.

On success: update `deployment.md` → `[x]`

On failure: update `deployment.md` → `[!]`, append the curl error, stop and report.

### Step 7: Apply apiUrl and certSha256 Tags

Mark `apiUrl and certSha256 tags applied` as `[/]` in `deployment.md`.

See `references/tagging.md` for full doctl commands for each tag.

Apply `kv:apiUrl` (hex-encode the URL string), then `kv:certSha256` (use the
value as-is — it is already hex).

Update `deployment.md` → `[x]`

### Step 8: Save Management Info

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
```

- [ ] **Step 2: Validate YAML frontmatter is valid**

```bash
python3 -c "
import sys
content = open('skills/digitalocean-deploy/SKILL.md').read()
assert content.startswith('---'), 'Missing frontmatter open'
end = content.index('---', 3)
import yaml
fm = yaml.safe_load(content[3:end])
assert 'name' in fm, 'Missing name'
assert 'description' in fm, 'Missing description'
print('Frontmatter OK:', fm['name'])
"
```

Expected: `Frontmatter OK: digitalocean-deploy`

- [ ] **Step 3: Commit**

```bash
git add skills/digitalocean-deploy/SKILL.md
git commit -m "feat: write digitalocean-deploy SKILL.md with interview and execution workflow"
```

---

### Task 5: Package and Validate the Skill

**Files:**
- Read: `skills/digitalocean-deploy/` (consumed by packager)

- [ ] **Step 1: Run the package script**

```bash
python3 /Users/fortuna/.claude/plugins/marketplaces/anthropic-agent-skills/skills/skill-creator/scripts/package_skill.py \
  skills/digitalocean-deploy
```

Expected: no validation errors, produces `digitalocean-deploy.skill` in the current directory or `skills/digitalocean-deploy/`.

If validation errors appear, fix them and re-run before committing.

- [ ] **Step 2: Verify the .skill file**

```bash
python3 -c "
import zipfile, os
path = 'digitalocean-deploy.skill'
if not os.path.exists(path):
    # Check alternate output locations
    import glob
    matches = glob.glob('**/*.skill', recursive=True)
    print('Found:', matches)
else:
    with zipfile.ZipFile(path) as z:
        print('Contents:', z.namelist())
"
```

Expected: SKILL.md, DESIGN.md, and references/tagging.md all present in the zip.

- [ ] **Step 3: Commit**

```bash
git add .
git commit -m "feat: package digitalocean-deploy skill"
```

---

## Self-Review

**Spec coverage check:**

| Spec requirement | Task |
|-----------------|------|
| Interview: doctl auth check | Task 4, Prerequisites section |
| Interview: region with recommendation | Task 4, Interview §1 |
| Interview: size with recommendation | Task 4, Interview §2 |
| Interview: droplet name with default | Task 4, Interview §3 |
| Interview: SSH key list + generate option | Task 4, Interview §4 |
| Interview: DO project list + recommend | Task 4, Interview §5 |
| Interview: local state dir root | Task 4, Interview §6 |
| Confirmation summary | Task 4, Confirmation Summary section |
| Create local state dir before remote ops | Task 4, Execution Step 1 |
| spec.json schema | Task 4, Execution Step 1 |
| deployment.md checklist with [x]/[/]/[!] | Task 4, Execution Step 1 + all steps |
| Create Droplet + poll for IP | Task 4, Execution Step 2 |
| Assign to DO project | Task 4, Execution Step 2 |
| Verify SSH with retry | Task 4, Execution Step 3 |
| Apply kv:install-started tag | Task 4, Execution Step 4 |
| Run install_server.sh from OutlineFoundation/outline-apps | Task 4, Execution Step 5 |
| Parse apiUrl and certSha256 from output | Task 4, Execution Step 5 + references/tagging.md |
| Verify Outline running | Task 4, Execution Step 6 |
| Apply kv:apiUrl and kv:certSha256 tags | Task 4, Execution Step 7 |
| management.json schema | Task 4, Execution Step 8 |
| Report to user with Outline Manager instructions | Task 4, Execution Step 9 |
| On failure: [!] in checklist + error detail | Task 4, each step's failure path |
| On install failure: kv:install-error tag | Task 4, Execution Step 5 failure path |
| DESIGN.md per repo convention | Task 3 |
| references/tagging.md with hex encoding + doctl commands | Task 2 |
| Package with package_skill.py | Task 5 |

All spec requirements covered. ✓

**Placeholder scan:** No TBD, TODO, or "similar to task N" patterns. ✓

**Type consistency:** No typed interfaces — skill files are markdown. ✓
