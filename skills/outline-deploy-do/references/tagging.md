# DigitalOcean Tag Encoding

Outline Manager discovers servers by reading `kv:*` tags on Droplets.
DigitalOcean tags only allow `[A-Za-z0-9:_-]`, so values are hex-encoded.

## Tag Format

`kv:<key>:<hex-encoded-value>`

DigitalOcean tag names are limited to 255 characters. A typical `kv:apiUrl` tag
(~10-char prefix + ~90-char hex URL) is well within this limit.

## Hex Encoding

```python
# Encode a value to hex in Python
hex_val = "your-value".encode("utf-8").hex()

# Example: encode "true"
hex_val = "true".encode("utf-8").hex()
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

## Applying Tags with Python urllib

Tag names containing colons must be percent-encoded in the URL path
(`kv:key:value` → `kv%3Akey%3Avalue`).

```python
import json
import urllib.parse
import urllib.request

tag = f"kv:<key>:<hex-value>"
tag_enc = urllib.parse.quote(tag, safe="")

token = "your_api_token"
headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json",
}

# Step 1: create the tag in DO
req1 = urllib.request.Request(
    "https://api.digitalocean.com/v2/tags",
    data=json.dumps({"name": tag}).encode("utf-8"),
    headers=headers,
)
urllib.request.urlopen(req1)

# Step 2: apply the tag to the droplet
req2 = urllib.request.Request(
    f"https://api.digitalocean.com/v2/tags/{tag_enc}/resources",
    data=json.dumps(
        {
            "resources": [
                {"resource_id": "droplet_id", "resource_type": "droplet"}
            ]
        }
    ).encode("utf-8"),
    headers=headers,
)
urllib.request.urlopen(req2)
```

Note: `deploy.py` handles all tagging automatically via its `tag_apply`
function. These code snippets are documented here for reference and manual recovery.

## Parsing Installer Output

The Outline installer (`install_server.sh`) outputs the following to stdout on success:

```
CONGRATULATIONS! Your Outline server is up and running.

To manage your Outline server, please copy the following line (including curly
brackets) into Step 2 of the Outline Manager interface:

{"apiUrl":"https://1.2.3.4:12345/AbCdEfGhIjK","certSha256":"abc123..."}
```

Parse `apiUrl` and `certSha256` in Python:

```python
import json
import re

match = re.search(r'{"apiUrl":"[^"]*","certSha256":"[^"]*"}', installer_output)
if match:
    data = json.loads(match.group(0))
    api_url = data["apiUrl"]
    cert_sha256 = data["certSha256"]
```
