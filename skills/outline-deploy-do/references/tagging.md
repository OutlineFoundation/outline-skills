# DigitalOcean Tag Encoding

Outline Manager discovers servers by reading `kv:*` tags on Droplets.
DigitalOcean tags only allow `[A-Za-z0-9:_-]`, so values are hex-encoded.

## Tag Format

`kv:<key>:<hex-encoded-value>`

DigitalOcean tag names are limited to 255 characters. A typical `kv:apiUrl` tag
(~10-char prefix + ~90-char hex URL) is well within this limit.

## Hex Encoding

```bash
# Encode a value to hex using python3
python3 -c "import sys; sys.stdout.write(sys.argv[1].encode('utf-8').hex())" "your-value"

# Example: encode "true"
python3 -c "import sys; sys.stdout.write(sys.argv[1].encode('utf-8').hex())" "true"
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

## Applying Tags with curl

Tag names containing colons must be percent-encoded in the URL path
(`kv:key:value` → `kv%3Akey%3Avalue`). Use python3 for the encoding.

```bash
# Encode the tag name for use in the URL path
TAG="kv:<key>:<hex-value>"
TAG_ENC=$(python3 -c "import urllib.parse, sys; sys.stdout.write(urllib.parse.quote(sys.argv[1], safe=''))" "${TAG}")

# Step 1: create the tag in DO
curl -sf -X POST "https://api.digitalocean.com/v2/tags" \
  -H "Authorization: Bearer ${DIGITALOCEAN_TOKEN}" \
  -H "Content-Type: application/json" \
  -d "{\"name\":\"${TAG}\"}"

# Step 2: apply the tag to the droplet
curl -sf -X POST "https://api.digitalocean.com/v2/tags/${TAG_ENC}/resources" \
  -H "Authorization: Bearer ${DIGITALOCEAN_TOKEN}" \
  -H "Content-Type: application/json" \
  -d "{\"resources\":[{\"resource_id\":\"${DROPLET_ID}\",\"resource_type\":\"droplet\"}]}"
```

Note: `deploy.sh` handles all tagging automatically via its `tag_apply`
function. These commands are documented here for reference and manual recovery.

## Parsing Installer Output

The Outline installer (`install_server.sh`) outputs the following to stdout on success:

```
CONGRATULATIONS! Your Outline server is up and running.

To manage your Outline server, please copy the following line (including curly
brackets) into Step 2 of the Outline Manager interface:

{"apiUrl":"https://1.2.3.4:12345/AbCdEfGhIjK","certSha256":"abc123..."}
```

Parse `apiUrl` and `certSha256`:

```bash
JSON=$(echo "${INSTALLER_OUTPUT}" | grep -o '{"apiUrl":"[^"]*","certSha256":"[^"]*"}')
API_URL=$(echo "${JSON}" | python3 -c "import sys, json; print(json.load(sys.stdin)['apiUrl'])")
CERT=$(echo "${JSON}"    | python3 -c "import sys, json; print(json.load(sys.stdin)['certSha256'])")
```
