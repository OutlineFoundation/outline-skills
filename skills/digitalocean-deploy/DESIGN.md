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
