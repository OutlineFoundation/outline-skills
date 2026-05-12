---
name: outline-deploy-do
description: Deploy an Outline VPN server to DigitalOcean. Use when the user asks to deploy, set up, install, or provision an Outline VPN or Outline proxy server on DigitalOcean. Guides through a structured interview (API token, region, droplet size, name, SSH key, project, state directory), shows a confirmation summary, then executes the full deployment via scripts/deploy.sh. Creates a local state directory with spec.json, state.json, a deployment.md log, and management.json with the Outline Manager API URL and certificate.
---

# Deploy Outline VPN to DigitalOcean

Deploys an Outline VPN server to a DigitalOcean Droplet. Creates a
local state directory for tracking and recovery.

## Available scripts

- **`scripts/do.sh`** — DigitalOcean API helper.
- **`scripts/deploy.sh`** — Runs the full Outline deployment.

## Prerequisites

Check dependencies:

```bash
curl --version && python3 --version && ssh -V && ssh-keyscan 2>&1 | head -1
```

Check that a DigitalOcean token is stored and valid:

```bash
scripts/do.sh account-info
```

When the token is stored in macOS Keychain or Linux secret-tool, run
`scripts/do.sh` outside the Codex sandbox with a narrow approval for this
helper. These commands need host credential access; do not request broad shell
or Keychain access.

If this fails because the token is missing, ask the user to store it locally.
Do not ask the user to paste the token into chat and do not pass it as a command
argument. The command reads from stdin or a hidden terminal prompt:

```bash
scripts/do.sh store-token
```

`store-token` saves to the macOS Keychain, Linux secret-tool (GNOME Keyring),
or `~/.config/outline-deploy-do/token` — whichever is available. The token only
needs to be stored once; all subsequent script calls retrieve it automatically.
On macOS, `store-token` must be run interactively so Keychain's `security`
command can prompt without receiving the token as a command-line argument.

Tokens are generated at: https://cloud.digitalocean.com/account/api/tokens

---

## Interview Phase

Run `scripts/do.sh` commands outside the sandbox when using a Keychain-backed
token.

Ask questions **one at a time** in the order below. Use `AskUserQuestion` with
selectable options wherever a fixed list is available; always include "Other" as
an option so the user can type a custom value. Record all answers for the
confirmation summary. Do not begin execution until the user confirms.

### 1. Region

```bash
scripts/do.sh list-regions
```

Build an `AskUserQuestion` asking which region to deploy to. Frame the question
so the user understands the region should be close to their audience for best
performance — e.g. "Which region should the server be in? Choose the one
closest to your audience."

Build options from the command output, labelled `<slug> — <name>`. Recommend
based on the user's location or stated audience:
- US East: `nyc1`, `nyc3`
- US West: `sfo3`
- Europe: `ams3`, `lon1`, `fra1`
- Asia Pacific: `sgp1`, `blr1`, `syd1`

Mark the most appropriate recommendation as the first option. Include "Other"
so the user can describe their audience (e.g. "Myanmar", "Central Asia") or
enter a custom slug. If they describe a location instead of a slug, map it to
the nearest available region from the `list-regions` output.

### 2. Droplet Size

```bash
scripts/do.sh list-sizes <region>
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
scripts/do.sh list-keys
```

The command outputs a list of local SSH public keys found in `~/.ssh` in tab-separated format: `<public-key-path> \t <fingerprint> \t <do-name>`.

Build an `AskUserQuestion` to let the user select an SSH key. For each local key:
- If `<do-name>` is present, label the option: `<public-key-path> — <do-name> (<fingerprint>)`
- If `<do-name>` is empty, label the option: `<public-key-path> — Not on DigitalOcean (<fingerprint>)`

Also include an option to "Generate a new SSH key" and "Other" (to enter a private key path and fingerprint manually).

Recommend the most appropriate existing key if available (e.g. an existing `outline` key or standard `id_ed25519`).

Handle the selection as follows:
- **Existing local key already on DigitalOcean** (`<do-name>` is present): Strip `.pub` from `<public-key-path>` and record it as `<key-path>`. Record `<fingerprint>`.
- **Existing local key not on DigitalOcean** (`<do-name>` is empty): Ask the user for a name to identify this key on DigitalOcean (defaulting to `outline-key`). Then import it:

```bash
scripts/do.sh import-key <name> <public-key-path>
```

Strip `.pub` from `<public-key-path>` and record it as `<key-path>`. Record the `<fingerprint>` returned by `import-key`.
- **Generate a new SSH key**: Ask for a name (defaulting to `outline-key`). Then generate and import:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/outline_do -N ""
scripts/do.sh import-key outline-key ~/.ssh/outline_do.pub
```

Record `~/.ssh/outline_do` as `<key-path>` and the `<fingerprint>` returned by `import-key`.

### 5. DigitalOcean Project

```bash
scripts/do.sh list-projects
```

Build an `AskUserQuestion` with one option per existing project, labelled
`<name>`. Include an option "Create new 'Outline' project" and "Other" for a
custom project name. If "Create new" is selected:

```bash
scripts/do.sh create-project Outline
```

Record the project name and project ID from the output.

### 6. Local State Directory Root

Ask with `AskUserQuestion`:
- Current working directory (Recommended)
- Other (custom path)

The deployment will create: `<root>/<project-name>/<droplet-name>/`

Note: if the project name contains spaces, replace them with hyphens in the
path (e.g. "My VPN" → `my-vpn`).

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

Run `scripts/deploy.sh` outside the sandbox when using a Keychain-backed token.

Run the deployment script with all interview answers:

```bash
scripts/deploy.sh \
  --name        <droplet-name> \
  --region      <region> \
  --size        <size> \
  --ssh-fingerprint <fingerprint> \
  --ssh-key-path    <key-path> \
  --project-id  <project-id> \
  --state-dir   <root>/<project-name>/<droplet-name>
```

The script runs all steps, logging progress to `deployment.md` and saving
runtime state to `state.json`. If it fails partway through, re-running the
same command resumes from the first incomplete step.

On completion it prints the management API URL and certificate SHA256.
Show these to the user along with instructions for Outline Manager.
