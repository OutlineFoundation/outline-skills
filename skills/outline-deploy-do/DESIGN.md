# Design: outline-deploy-do

## Purpose

Guided deployment of an Outline VPN server to a DigitalOcean Droplet. Handles
API authentication, Droplet provisioning, SSH, Outline installation, DO tagging,
and management credential storage.

## Key Decisions

**Robust polling and idempotence under `set -euo pipefail`:** All shell scripts execute with strict error handling enabled (`set -e`). To ensure early Droplet boot delays or transient API glitches do not cause unwanted script aborts when executed by an agent, all polling loops (`ssh-keyscan` and IP assignment) and non-idempotent operations (tagging and SSH key import) explicitly catch failures (`|| true` or try/except blocks) and execute graceful fallback paths.

**Linear interview → execute:** All config gathered upfront, one confirmation,
then uninterrupted execution. The local state directory provides recovery without
interactive checkpoints.

**Two-script architecture:** The skill uses two shell scripts that ship in
`scripts/`:

- `do.sh` — read-only API queries for the interview phase (list regions, sizes,
  SSH keys, projects). Called once per question to populate `AskUserQuestion`
  options. All list endpoints use `per_page=200` to avoid silently truncating
  accounts with more than 20 items. `list-sizes` accepts an optional `<region>`
  argument and filters by `size["regions"]`, so only sizes available in the
  chosen region are shown.
- `deploy.sh` — the full deployment, called once after confirmation with all
  interview answers as arguments. Runs all steps and handles recovery.

This keeps the skill's bash blocks minimal and readable, encapsulates all curl
pipelines and JSON parsing in versioned scripts, and avoids any binary
dependency beyond `curl` and `python3`.

**Token stored in system keychain, not env var:** AI agents can't modify their
own environment mid-session, so `export DIGITALOCEAN_TOKEN=...` doesn't work.
Instead, `do.sh store-token` writes once to the best available store — macOS
Keychain, Linux secret-tool, or `~/.config/outline-deploy-do/token` — and all
subsequent script calls retrieve it via `get_token()` in `lib.sh`. The env var
is still checked first so CI and explicit overrides continue to work.

`store-token` intentionally does not accept the token as an argument. It reads
from stdin when piped, or from a hidden `/dev/tty` prompt when run
interactively. This keeps the token out of agent chat, shell history, and the
`do.sh` process arguments. On macOS, interactive storage delegates the hidden
prompt to `security add-generic-password -w` instead of passing the token as the
`-w` argument value. Non-interactive stdin storage is refused on macOS Keychain
because the safe Keychain CLI path is the native prompt; stdin remains available
for Linux secret-tool and the explicit config-file fallback.

When the token is stored in macOS Keychain or Linux secret-tool, `do.sh` and
`deploy.sh` must run outside the Codex sandbox because those host credential
stores are not available inside the sandbox. The skill should request narrow
sandbox escalation for the specific helper command instead of broad shell or
Keychain access.

The keychain service name is `outline-deploy-do` (matching the skill name) to
avoid collisions with other tools that may store their own DigitalOcean tokens
(e.g. doctl uses a separate config file).

**curl-only, no doctl:** All DigitalOcean API calls use `curl` + `python3`.
This removes the `doctl` binary as a dependency, which simplifies setup in
environments where installing it is awkward (containers, CI, fresh VMs).
Authentication is via `DIGITALOCEAN_TOKEN` in the environment.

**state.json for recovery, deployment.md for humans:** `deploy.sh` persists
runtime state (droplet ID, IP, apiUrl, certSha256) in `state.json`. On re-run,
it reads this file and skips steps whose output is already recorded. The script
never parses `deployment.md` — that file is an append-only timestamped log for
human review only.

The two non-idempotent or slow steps that drive recovery:
- Step 2 (droplet creation): gated on `state.json.droplet_id` — a second run
  will not create a second droplet.
- Step 7 (Outline installer, ~2 min): gated on `state.json.api_url` — skipped
  if already succeeded.

All other steps (SSH keyscan, SSH verify, metrics agent, tags, management.json)
are idempotent and always run on re-entry.

**Local state directory:** `<root>/<project-name>/<droplet-name>/` created
before any remote operations. Contains:
- `spec.json` — deployment parameters (inputs)
- `state.json` — runtime state (droplet ID, IP, apiUrl, certSha256)
- `deployment.md` — append-only timestamped log
- `management.json` — management credentials (written on success)

**Generic installer, not DO-specific:** Uses `install_server.sh` (not
`do_install_server.sh`). The DO-specific script handles tagging internally and
requires the DO token on the server — both avoided here.

**Installer fetched from `master`:** The installer URL points to the `master`
branch rather than a pinned tag or commit SHA. This ensures deployments always
use the latest installer, which typically includes bug fixes. The trade-off is
that an upstream breaking change would immediately affect new deployments.
Pinning to a release tag is worth revisiting once the upstream release cadence
is stable.

**SSH host-key pinning via `ssh-keyscan`:** Step 4 runs `ssh-keyscan` to fetch
and store the Droplet's host key into `~/.ssh/known_hosts` before any SSH
command runs. This eliminates the MITM window that `StrictHostKeyChecking=no`
would leave open.

**Local SSH key-path discovery:** The interview phase does not ask for the
private-key path immediately after a DigitalOcean SSH key is selected. It first
enumerates local `~/.ssh/*.pub` files that have corresponding private-key files,
computes both MD5 and SHA256 fingerprints with `ssh-keygen`, and compares them
to the selected DigitalOcean fingerprint after normalizing prefixes and case.
An exact single match is accepted automatically. If there are multiple matches
or no matches, the skill shows a selector of candidate private-key paths with an
explicit free-entry option.

**DigitalOcean tag strategy:** Outline Manager discovers servers by looking for
Droplets with the `shadowbox` tag. This tag is applied at Droplet creation time
(via the `tags` field in the create payload) so the server is immediately
visible to the Manager even before Outline is installed.

Once Outline is installed, the `kv:apiUrl` and `kv:certSha256` tags carry the
management credentials. Values are hex-encoded due to DO tag character
restrictions. See `references/tagging.md` for encoding details.
