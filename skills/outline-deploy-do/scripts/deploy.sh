#!/usr/bin/env bash
set -euo pipefail

# Deploys an Outline VPN server to a DigitalOcean Droplet.
# Called after the interview phase with all parameters resolved.
# Safe to re-run after a partial failure: reads state.json to resume.
#
# Requires: curl, python3, ssh, ssh-keyscan.
# Token is read from the system keychain, config file, or DIGITALOCEAN_TOKEN env var.
#
# Usage:
#   deploy.sh \
#     --name <droplet-name> \
#     --region <slug> \
#     --size <slug> \
#     --ssh-fingerprint <fingerprint> \
#     --ssh-key-path <path> \
#     --project-id <id> \
#     --state-dir <path>

source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

# Globals set by parse_args and setup_paths; shared across step functions.
NAME=; REGION=; SIZE=; SSH_FINGERPRINT=; SSH_KEY_PATH=; PROJECT_ID=; STATE_DIR=
SPEC=; STATE=; LOG=; MGMT=
IMAGE="ubuntu-22-04-x64"

# Runtime state populated by step functions and persisted to state.json.
DROPLET_ID=; DROPLET_IP=; API_URL=; CERT=

# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

log() {
  local msg="[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"
  echo "${msg}" | tee -a "${LOG}"
}

die() {
  log "FAILED: $*"
  exit 1
}

api_get() {
  curl -sf -H "Authorization: Bearer ${DIGITALOCEAN_TOKEN}" "$@"
}

api_post() {
  curl -sf -X POST \
    -H "Authorization: Bearer ${DIGITALOCEAN_TOKEN}" \
    -H "Content-Type: application/json" \
    "$@"
}

state_get() {
  python3 -c "
import json, sys
try:
    d = json.load(open(sys.argv[1]))
    print(d.get(sys.argv[2], ''))
except Exception:
    print('')
" "${STATE}" "$1"
}

state_set() {
  python3 -c "
import json, sys
try:
    d = json.load(open(sys.argv[1]))
except Exception:
    d = {}
d[sys.argv[2]] = sys.argv[3]
json.dump(d, open(sys.argv[1], 'w'), indent=2)
" "${STATE}" "$1" "$2"
}

hex_encode() {
  python3 -c "import sys; sys.stdout.write(sys.argv[1].encode('utf-8').hex())" "$1"
}

url_encode() {
  python3 -c "import urllib.parse, sys; sys.stdout.write(urllib.parse.quote(sys.argv[1], safe=''))" "$1"
}

destroy_hint() {
  echo "Note: the Droplet is still running and billing has started." >&2
  echo "To destroy: curl -sf -X DELETE https://api.digitalocean.com/v2/droplets/${DROPLET_ID:-?} -H 'Authorization: Bearer \$DIGITALOCEAN_TOKEN'" >&2
}

tag_apply() {
  local key=$1 value=$2 droplet_id=$3 hex tag tag_enc
  if [[ "${key}" == "certSha256" ]]; then
    hex="${value}"
  else
    hex=$(hex_encode "${value}")
  fi
  tag="kv:${key}:${hex}"
  tag_enc=$(url_encode "${tag}")
  # Suppress set -e aborts on tag creation and assignment if tags already exist or API hiccups occur
  api_post "https://api.digitalocean.com/v2/tags" \
    -d "{\"name\":\"${tag}\"}" > /dev/null || true
  api_post "https://api.digitalocean.com/v2/tags/${tag_enc}/resources" \
    -d "{\"resources\":[{\"resource_id\":\"${droplet_id}\",\"resource_type\":\"droplet\"}]}" > /dev/null || true
}

# ---------------------------------------------------------------------------
# Argument parsing and setup
# ---------------------------------------------------------------------------

parse_args() {
  while [[ $# -gt 0 ]]; do
    case $1 in
      --name)            NAME=$2;            shift 2 ;;
      --region)          REGION=$2;          shift 2 ;;
      --size)            SIZE=$2;            shift 2 ;;
      --ssh-fingerprint) SSH_FINGERPRINT=$2; shift 2 ;;
      --ssh-key-path)    SSH_KEY_PATH=$2;    shift 2 ;;
      --project-id)      PROJECT_ID=$2;      shift 2 ;;
      --state-dir)       STATE_DIR=$2;       shift 2 ;;
      *) echo "Unknown argument: $1" >&2; exit 1 ;;
    esac
  done

  for var in NAME REGION SIZE SSH_FINGERPRINT SSH_KEY_PATH PROJECT_ID STATE_DIR; do
    [[ -n "${!var}" ]] || { echo "Missing --$(echo "${var}" | tr '[:upper:]' '[:lower:]' | tr '_' '-')" >&2; exit 1; }
  done

  DIGITALOCEAN_TOKEN=$(get_token) || exit 1
}

setup_paths() {
  SPEC="${STATE_DIR}/spec.json"
  STATE="${STATE_DIR}/state.json"
  LOG="${STATE_DIR}/deployment.md"
  MGMT="${STATE_DIR}/management.json"
}

# ---------------------------------------------------------------------------
# Deployment steps
# ---------------------------------------------------------------------------

step1_init_state_dir() {
  mkdir -p "${STATE_DIR}"

  if [[ ! -f "${SPEC}" ]]; then
    python3 -c "
import json, sys
json.dump({
    'droplet_name':        sys.argv[1],
    'region':              sys.argv[2],
    'size':                sys.argv[3],
    'image':               sys.argv[4],
    'ssh_key_fingerprint': sys.argv[5],
    'project_id':          sys.argv[6],
    'created_at':          sys.argv[7],
}, open(sys.argv[8], 'w'), indent=2)
" "${NAME}" "${REGION}" "${SIZE}" "${IMAGE}" "${SSH_FINGERPRINT}" \
  "${PROJECT_ID}" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${SPEC}"
  fi

  [[ -f "${STATE}" ]] || echo '{}' > "${STATE}"

  log "=== Outline Deployment: ${NAME} ==="
  log "Project: https://cloud.digitalocean.com/projects/${PROJECT_ID}"
  log "Spec saved"
}

step2_create_droplet() {
  DROPLET_ID=$(state_get droplet_id)
  [[ -n "${DROPLET_ID}" ]] && return

  log "Creating droplet..."
  local payload
  payload=$(python3 -c "
import json, sys
print(json.dumps({
    'name':       sys.argv[1],
    'region':     sys.argv[2],
    'size':       sys.argv[3],
    'image':      sys.argv[4],
    'ssh_keys':   [sys.argv[5]],
    'ipv6':       True,
    'monitoring': True,
    'tags':       ['shadowbox'],
    'project_id': sys.argv[6],
}))
" "${NAME}" "${REGION}" "${SIZE}" "${IMAGE}" "${SSH_FINGERPRINT}" "${PROJECT_ID}")

  DROPLET_ID=$(api_post "https://api.digitalocean.com/v2/droplets" -d "${payload}" \
    | python3 -c "import sys, json; print(json.load(sys.stdin)['droplet']['id'])")
  state_set droplet_id "${DROPLET_ID}"
  log "Droplet created (ID: ${DROPLET_ID}) — https://cloud.digitalocean.com/droplets/${DROPLET_ID}"
}

step3_wait_for_ip() {
  DROPLET_IP=$(state_get droplet_ip)
  [[ -n "${DROPLET_IP}" ]] && return

  log "Waiting for IP (up to 2 minutes)..."
  local i
  for i in $(seq 1 24); do
    # Catch momentary API/network failures during polling so set -e does not abort the deployment
    DROPLET_IP=$(api_get "https://api.digitalocean.com/v2/droplets/${DROPLET_ID}" 2>/dev/null \
      | python3 -c "
import sys, json
try:
    nets = json.load(sys.stdin)['droplet']['networks']['v4']
    pub = [n for n in nets if n['type'] == 'public']
    print(pub[0]['ip_address'] if pub else '')
except Exception:
    print('')
" || true)
    [[ -n "${DROPLET_IP}" ]] && break
    sleep 5
  done

  if [[ -z "${DROPLET_IP}" ]]; then
    destroy_hint
    die "Droplet ${DROPLET_ID} did not receive a public IP within 2 minutes."
  fi
  state_set droplet_ip "${DROPLET_IP}"
  log "IP assigned: ${DROPLET_IP}"
}

step4_ssh_keyscan() {
  log "Fetching host key (up to 2 minutes)..."
  local i result
  for i in $(seq 1 12); do
    # Explicitly catch non-zero exit status from ssh-keyscan during early boot under set -e
    result=$(ssh-keyscan -H "${DROPLET_IP}" 2>/dev/null || true)
    if [[ -n "${result}" ]]; then
      echo "${result}" >> ~/.ssh/known_hosts
      break
    fi
    if [[ ${i} -eq 12 ]]; then
      destroy_hint
      die "SSH port did not open within 2 minutes."
    fi
    sleep 10
  done
  log "Host key fetched"
}

step5_verify_ssh() {
  log "Verifying SSH connectivity..."
  ssh -o ConnectTimeout=10 -i "${SSH_KEY_PATH}" root@"${DROPLET_IP}" "echo ok" > /dev/null || {
    destroy_hint
    die "SSH verification failed."
  }
  log "SSH verified"
}

step6_install_started_tag() {
  log "Applying install-started tag..."
  tag_apply install-started true "${DROPLET_ID}"
  log "Tag applied: install-started"
}

step7_run_installer() {
  API_URL=$(state_get api_url)
  CERT=$(state_get cert_sha256)
  [[ -n "${API_URL}" ]] && return

  log "Running Outline installer (~2 minutes)..."
  local installer_output installer_exit=0
  installer_output=$(ssh -i "${SSH_KEY_PATH}" root@"${DROPLET_IP}" \
    "bash <(curl -sSL https://raw.githubusercontent.com/OutlineFoundation/outline-apps/master/server_manager/install_scripts/install_server.sh)" \
    2>&1) || installer_exit=$?

  if [[ ${installer_exit} -ne 0 ]]; then
    local msg hex tag_enc
    msg="INSTALL_SCRIPT_FAILED: ${installer_exit}"
    hex=$(hex_encode "${msg}")
    tag_enc=$(url_encode "kv:install-error:${hex}")
    api_post "https://api.digitalocean.com/v2/tags" \
      -d "{\"name\":\"kv:install-error:${hex}\"}" > /dev/null || true
    api_post "https://api.digitalocean.com/v2/tags/${tag_enc}/resources" \
      -d "{\"resources\":[{\"resource_id\":\"${DROPLET_ID}\",\"resource_type\":\"droplet\"}]}" > /dev/null || true
    destroy_hint
    die "Outline installer exited with ${installer_exit}."
  fi

  local json
  json=$(echo "${installer_output}" | grep -o '{"apiUrl":"[^"]*","certSha256":"[^"]*"}')
  if [[ -z "${json}" ]]; then
    destroy_hint
    die "Installer succeeded but management JSON not found in output."
  fi

  API_URL=$(echo "${json}" | python3 -c "import sys, json; print(json.load(sys.stdin)['apiUrl'])")
  CERT=$(echo "${json}"    | python3 -c "import sys, json; print(json.load(sys.stdin)['certSha256'])")
  state_set api_url     "${API_URL}"
  state_set cert_sha256 "${CERT}"
  log "Outline installed"
}

step8_install_metrics_agent() {
  log "Installing metrics agent..."
  ssh -i "${SSH_KEY_PATH}" root@"${DROPLET_IP}" \
    "curl -sSL https://repos.insights.digitalocean.com/install.sh | bash" \
    || log "Warning: metrics agent installation failed (non-fatal)"
  log "Metrics agent installed"
}

step9_verify_outline() {
  log "Verifying Outline API..."
  curl -sk "${API_URL}/access-keys" \
    | python3 -c "import sys, json; json.load(sys.stdin)" > /dev/null || {
    destroy_hint
    die "Outline API not responding at ${API_URL}"
  }
  log "Outline API verified"
}

step10_apply_management_tags() {
  log "Applying management tags..."
  tag_apply apiUrl     "${API_URL}" "${DROPLET_ID}"
  tag_apply certSha256 "${CERT}"    "${DROPLET_ID}"
  log "Management tags applied"
}

step11_save_management_json() {
  [[ -f "${MGMT}" ]] && return
  python3 -c "
import json, sys
json.dump({
    'api_url':     sys.argv[1],
    'cert_sha256': sys.argv[2],
    'droplet_ip':  sys.argv[3],
    'droplet_id':  int(sys.argv[4]),
}, open(sys.argv[5], 'w'), indent=2)
" "${API_URL}" "${CERT}" "${DROPLET_IP}" "${DROPLET_ID}" "${MGMT}"
  log "Management info saved"
}

report() {
  echo ""
  echo "Deployment complete!"
  echo ""
  echo "Management API URL : ${API_URL}"
  echo "Certificate SHA256 : ${CERT}"
  echo ""
  echo "To manage this server:"
  echo "  1. Open Outline Manager — https://getoutline.org"
  echo "  2. Click 'Set up Outline anywhere'"
  echo "  3. Paste the management API URL when prompted"
  echo ""
  echo "State directory: ${STATE_DIR}"
  echo "  spec.json        — deployment parameters"
  echo "  state.json       — runtime state (for recovery)"
  echo "  deployment.md    — deployment log"
  echo "  management.json  — management credentials (keep this safe)"
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

main() {
  parse_args "$@"
  setup_paths

  step1_init_state_dir
  step2_create_droplet
  step3_wait_for_ip
  step4_ssh_keyscan
  step5_verify_ssh
  step6_install_started_tag
  step7_run_installer
  step8_install_metrics_agent
  step9_verify_outline
  step10_apply_management_tags
  step11_save_management_json
  report
}

main "$@"
