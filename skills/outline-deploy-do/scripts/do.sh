#!/usr/bin/env bash
set -euo pipefail

# DigitalOcean API queries for the outline-deploy-do interview phase.
# Usage: do.sh <subcommand> [args...]

source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

api_get() {
  curl -sf \
    -H "Authorization: Bearer ${DIGITALOCEAN_TOKEN}" \
    "$@"
}

api_post() {
  curl -sf \
    -X POST \
    -H "Authorization: Bearer ${DIGITALOCEAN_TOKEN}" \
    -H "Content-Type: application/json" \
    "$@"
}

# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

cmd_store_token() {
  if [[ $# -ne 0 ]]; then
    echo "Usage: do.sh store-token" >&2
    echo "Do not pass the token as a command-line argument; it will be read from stdin or a hidden prompt." >&2
    exit 1
  fi

  if [[ -t 0 ]] && command -v security &>/dev/null; then
    store_token_interactive
    return
  fi

  local token
  if [[ -t 0 ]]; then
    if [[ ! -r /dev/tty ]]; then
      echo "Cannot read token: no stdin data and /dev/tty is unavailable." >&2
      exit 1
    fi
    printf "DigitalOcean token: " > /dev/tty
    IFS= read -r -s token < /dev/tty
    printf "\n" > /dev/tty
  else
    IFS= read -r token || true
  fi

  if [[ -z "${token}" ]]; then
    echo "Cannot store an empty DigitalOcean token." >&2
    exit 1
  fi

  store_token "${token}"
}

cmd_account_info() {
  api_get "https://api.digitalocean.com/v2/account" \
    | python3 -c "import sys, json; a=json.load(sys.stdin)['account']; print(a['email'])"
}

cmd_list_regions() {
  api_get "https://api.digitalocean.com/v2/regions?per_page=200" \
    | python3 -c "
import sys, json
for r in json.load(sys.stdin)['regions']:
    if r['available']:
        print(r['slug'] + '\t' + r['name'])
"
}

cmd_list_sizes() {
  local region=${1:-}
  api_get "https://api.digitalocean.com/v2/sizes?per_page=200" \
    | python3 -c "
import sys, json
region = sys.argv[1]
for s in json.load(sys.stdin)['sizes']:
    if s['available'] and (not region or region in s['regions']):
        print(s['slug'] + '\t' + str(s['vcpus']) + '\t' + str(s['memory']) + '\t' + str(s['price_monthly']))
" "${region}"
}

cmd_list_keys() {
  api_get "https://api.digitalocean.com/v2/account/keys?per_page=200" \
    | python3 -c "
import sys, json
for k in json.load(sys.stdin)['ssh_keys']:
    print(k['name'] + '\t' + k['fingerprint'])
"
}

cmd_import_key() {
  # args: <name> <pubkey-file>
  # prints: fingerprint
  [[ $# -ge 2 ]] || { echo "Usage: do.sh import-key <name> <pubkey-file>" >&2; exit 1; }
  local name=$1 pub res
  pub=$(cat "$2")
  # Attempt to import the key. Silently catch HTTP 422/400 errors if the key name or public key already exists.
  res=$(api_post "https://api.digitalocean.com/v2/account/keys" \
    -d "$(python3 -c "import json, sys; print(json.dumps({'name': sys.argv[1], 'public_key': sys.argv[2]}))" "${name}" "${pub}")" 2>/dev/null || true)
  if [[ -n "${res}" ]]; then
    echo "${res}" | python3 -c "import sys, json; print(json.load(sys.stdin)['ssh_key']['fingerprint'])"
  else
    # If import failed (already exists), query existing keys and return the matching fingerprint.
    api_get "https://api.digitalocean.com/v2/account/keys?per_page=200" \
      | python3 -c "
import sys, json
fp = ''
for x in json.load(sys.stdin)['ssh_keys']:
    if x['name'] == sys.argv[1] or x['public_key'] == sys.argv[2] or (len(x['public_key'].split()) > 1 and len(sys.argv[2].split()) > 1 and x['public_key'].split()[1] == sys.argv[2].split()[1]):
        fp = x['fingerprint']
        break
print(fp)
" "${name}" "${pub}"
  fi
}

cmd_list_projects() {
  api_get "https://api.digitalocean.com/v2/projects?per_page=200" \
    | python3 -c "
import sys, json
for p in json.load(sys.stdin)['projects']:
    print(p['id'] + '\t' + p['name'])
"
}

cmd_create_project() {
  # args: <name>
  # prints: id <tab> name
  [[ $# -ge 1 ]] || { echo "Usage: do.sh create-project <name>" >&2; exit 1; }
  api_post "https://api.digitalocean.com/v2/projects" \
    -d "$(python3 -c "import json, sys; print(json.dumps({'name': sys.argv[1], 'purpose': 'VPN', 'environment': 'Production'}))" "$1")" \
    | python3 -c "import sys, json; p=json.load(sys.stdin)['project']; print(p['id'] + '\t' + p['name'])"
}

usage() {
  echo "Usage: do.sh <subcommand> [args...]" >&2
  echo "Subcommands:" >&2
  echo "  store-token               read token from stdin or hidden prompt and save it" >&2
  echo "  account-info              verify auth, print account email" >&2
  echo "  list-regions              print available regions (slug, name)" >&2
  echo "  list-sizes [<region>]     print available sizes for region (slug, vcpus, memory, price)" >&2
  echo "  list-keys                 print SSH keys (name, fingerprint)" >&2
  echo "  import-key <name> <file>  import public key, print fingerprint" >&2
  echo "  list-projects             print projects (id, name)" >&2
  echo "  create-project <name>     create project, print id and name" >&2
  exit 1
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

main() {
  local cmd=${1:-}
  shift || true

  # store-token handled before get_token() so it works when no token is stored yet.
  if [[ "${cmd}" == "store-token" ]]; then
    cmd_store_token "$@"
    return
  fi

  DIGITALOCEAN_TOKEN=$(get_token) || exit 1

  case "${cmd}" in
    account-info)    cmd_account_info    "$@" ;;
    list-regions)    cmd_list_regions    "$@" ;;
    list-sizes)      cmd_list_sizes      "$@" ;;
    list-keys)       cmd_list_keys       "$@" ;;
    import-key)      cmd_import_key      "$@" ;;
    list-projects)   cmd_list_projects   "$@" ;;
    create-project)  cmd_create_project  "$@" ;;
    *)               usage ;;
  esac
}

main "$@"
