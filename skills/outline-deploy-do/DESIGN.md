# Design: outline-deploy-do

## Purpose

Guided deployment of an Outline VPN server to a DigitalOcean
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

**Installer fetched from `master`:** The installer URL points to the `master`
branch rather than a pinned tag or commit SHA. This ensures deployments always
use the latest installer, which typically includes bug fixes. The trade-off is
that an upstream breaking change would immediately affect new deployments. Pinning
to a release tag is worth revisiting once the upstream release cadence is stable.

**Local state directory:** `<project>/<droplet-name>/` created before any remote
operations. Contains:
- `spec.json` — deployment parameters
- `deployment.md` — live checklist (`[ ]` pending, `[/]` in progress, `[x]` done, `[!]` failed)
- `management.json` — management credentials (written on success)

Enables recovery from partial failures without re-interviewing.

**SSH host-key pinning via `ssh-keyscan`:** Step 3 runs `ssh-keyscan` to fetch
and store the Droplet's host key into `~/.ssh/known_hosts` before any SSH
command runs. This eliminates the MITM window that `StrictHostKeyChecking=no`
would leave open. The `ssh-keyscan` call itself is unauthenticated, but the
window for interception is narrow (seconds after provisioning) and requires
active network interception rather than passive eavesdropping.

**DigitalOcean tag strategy:** Outline Manager discovers servers by looking for
Droplets with the `shadowbox` tag. This tag is applied at Droplet creation time
(via `--tag-name shadowbox`) so the server is immediately visible to the Manager
even before Outline is installed.

Once Outline is installed, the `kv:apiUrl` and `kv:certSha256` tags carry the
management credentials. Outline Manager reads these to connect to the server's
management API. Values are hex-encoded due to DO tag character restrictions.
See `references/tagging.md` for encoding details and doctl commands.
