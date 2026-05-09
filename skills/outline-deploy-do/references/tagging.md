# DigitalOcean Tag Encoding

Outline Manager discovers servers by reading `kv:*` tags on Droplets.
DigitalOcean tags only allow `[A-Za-z0-9:_-]`, so values are hex-encoded.

## Tag Format

`kv:<key>:<hex-encoded-value>`

DigitalOcean tag names are limited to 255 characters. A typical `kv:apiUrl` tag
(~10-char prefix + ~90-char hex URL) is well within this limit.

## Hex Encoding

```bash
# Encode a value to hex
# -p: plain hex output, -c 255: output as one line (default wraps at 16 bytes)
echo -n "your-value" | xxd -p -c 255

# Example: encode "true"
# -p: plain hex output, -c 255: output as one line (default wraps at 16 bytes)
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
# Extract the JSON line (assumes JSON is on its own line in the output)
JSON=$(echo "${INSTALLER_OUTPUT}" | grep -o '{"apiUrl":"[^"]*","certSha256":"[^"]*"}')

# Extract fields
API_URL=$(echo "${JSON}" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['apiUrl'])")
CERT=$(echo "${JSON}" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['certSha256'])")
```
