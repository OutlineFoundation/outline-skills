#!/usr/bin/env bash
# Shared utilities sourced by do.sh and deploy.sh.

KEYCHAIN_SERVICE="outline-deploy-do"

# Retrieve the DigitalOcean API token from the first available source:
#   1. DIGITALOCEAN_TOKEN env var (CI, explicit override)
#   2. macOS Keychain  (security)
#   3. Linux secret-tool  (GNOME Keyring / libsecret)
#   4. Config file  (~/.config/outline-deploy-do/token)
get_token() {
  if [[ -n "${DIGITALOCEAN_TOKEN:-}" ]]; then
    echo "${DIGITALOCEAN_TOKEN}"
    return 0
  fi

  if command -v security &>/dev/null; then
    local token
    token=$(security find-generic-password \
      -s "${KEYCHAIN_SERVICE}" -a "${USER}" -w 2>/dev/null) && {
      echo "${token}"
      return 0
    }
  fi

  if command -v secret-tool &>/dev/null; then
    local token
    token=$(secret-tool lookup \
      service "${KEYCHAIN_SERVICE}" username "${USER}" 2>/dev/null) && {
      echo "${token}"
      return 0
    }
  fi

  local config_file="${HOME}/.config/${KEYCHAIN_SERVICE}/token"
  if [[ -f "${config_file}" ]]; then
    cat "${config_file}"
    return 0
  fi

  echo "DigitalOcean token not found. Run: do.sh store-token <token>" >&2
  return 1
}

# Store the token in the best available keystore on this system.
store_token() {
  local token=$1
  if command -v security &>/dev/null; then
    security add-generic-password -U \
      -s "${KEYCHAIN_SERVICE}" -a "${USER}" -w "${token}"
    echo "Token stored in macOS Keychain (service: ${KEYCHAIN_SERVICE})"
  elif command -v secret-tool &>/dev/null; then
    printf '%s' "${token}" | secret-tool store \
      --label="DigitalOcean Token (${KEYCHAIN_SERVICE})" \
      service "${KEYCHAIN_SERVICE}" username "${USER}"
    echo "Token stored via secret-tool (service: ${KEYCHAIN_SERVICE})"
  else
    local config_dir="${HOME}/.config/${KEYCHAIN_SERVICE}"
    mkdir -p "${config_dir}"
    chmod 700 "${config_dir}"
    printf '%s' "${token}" > "${config_dir}/token"
    chmod 600 "${config_dir}/token"
    echo "Token stored in ${config_dir}/token"
  fi
}
