# Security Policy

## Supported Version
| Version | Supported |
| :--- | :---: |
| `2.3.x` | Yes |

## Safety & Security Boundaries
- **Advisory-Only Control:** WATT-OSC enforces `direct_grid_control: false` and `human_approval_required: true` across all MCP and CLI outputs. It never actuates breakers, switchgear, or live cluster schedulers directly.
- **MCP Path Sandboxing:** `watt_osc/mcp_server.py` restricts all file reads to `--allowed-root` via `_resolve_safe_path()`.
- **Scheduler Patch Sanitization:** `watt_osc/scheduler_patch.py` validates IDs against `^[A-Za-z0-9_.-]{1,64}$`, enforces RFC-1123 lowercase Kubernetes labels, and rejects non-finite or negative shift values.

## Reporting a Vulnerability
Please report security issues privately via GitHub Security Advisories on `https://github.com/metopq/watt-osc/security/advisories/new` rather than opening a public issue. Include a minimal reproduction script and affected module name.
