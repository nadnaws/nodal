# Nodal Standalone 0.3.1

Nodal owns the console, PIN authentication, configuration, usage counters, subscription service and engine lifecycle. The bundled Xray-core executable handles network traffic. Nodal starts its own unprivileged process. It does not import data from, stop, replace or require another administration service.

## Single-command installation

Run in an interactive Bash session on Ubuntu Server 22.04 or 24.04 with systemd, Python 3.10+, curl, tar, gzip and coreutils. Use an AMD64 or ARM64 server. This command supports fresh installations and in-place upgrades of a marked standalone installation.

**Upgrading from 0.3.0** — If the journal reports `PIN verifier permissions are too broad.` during startup, run the command below. It preserves your PIN, configuration and data. You do not need to change any file permissions. Version 0.3.1 handles the named-user read permission that systemd can apply to the temporary credential. The stored verifier should remain root-owned with mode 0600. If startup still fails, run `sudo journalctl -u nodal.service -b -n 20 --no-pager -o cat`. Redact private data before sharing logs.

```bash
(
  set +x
  set -euo pipefail
  f=$(mktemp)
  trap 'rm -f "$f"' EXIT
  read -rsp 'GitHub token: ' token
  echo
  printf 'Authorization: Bearer %s\n' "$token" |
    curl -qfsSL --proto '=https' -H @- -H 'Accept: application/octet-stream' https://api.github.com/repos/nadnaws/nodal/releases/assets/894443105 -o "$f"
  unset token
  echo "095966a159b56a1d1a1ac75460ef782675a8af027941e610f582fdf1e49f91cf  $f" | sha256sum -c -
  bash "$f"
)
```

Paste the entire block once. At the hidden prompt, enter a short-lived fine-grained GitHub token with resource owner **nadnaws**, repository **nadnaws/nodal** and **Contents → Read-only** permission. Keep the token out of commands and chat. The command passes a Bearer header through standard input and verifies the downloaded file before executing it. A failed download stops the command.

If GitHub returns HTTP 404, check that the token can access this specific private repository and read its contents. A token limited to public repositories will not work. If the error persists, sign in to GitHub and check that you can view the [release](https://github.com/nadnaws/nodal/releases/tag/v0.3.1).

The installer checks the embedded archive before requesting sudo, then prompts for a new six-digit Nodal PIN on first install. It removes the temporary package on exit. The TLS helper is available as `sudo /opt/nodal/configure-tls.sh`. Use the SSH forwarding command below to access the console.

For a verification-only run, replace `bash "$f"` with `bash "$f" --verify-only`. To audit the script before executing it, download the [private release asset](https://github.com/nadnaws/nodal/releases/tag/v0.3.1) through GitHub and check its SHA-256 against the release notes. The embedded checksum checks integrity, not publisher identity.

## Offline installation

Use a fresh Ubuntu Server 22.04 or 24.04 installation on AMD64 or ARM64 with systemd 249+, Python 3.10+ with OpenSSL and scrypt, coreutils, OpenSSL and unzip. The installer selects and checks the bundled engine. No package registry, network download, separate database service or Node runtime is needed for installation. Download the GitHub source ZIP for the v0.3.1 tag beforehand. Run the following from a private directory you control.

```sh
unzip nodal-0.3.1.zip
cd nodal-0.3.1
sudo ./install.sh
```

Set a six-digit PIN at the prompt. There is no default PIN. The installer creates a system account named `nodal`, installs one systemd unit and checks both local listeners. It refuses to overwrite unknown installations. Reinstalling a marked standalone installation preserves configuration, PIN and state and restarts the service. Existing deployments and credentials require a separate migration plan.

On your computer, substitute your actual SSH destination and leave the tunnel open.

```sh
ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 user@server
```

Visit [the private console](http://127.0.0.1:8765/). The PIN is a secondary gate behind SSH. Never expose the admin port through a public proxy. Use a trusted, single-administrator host. Local users with access to the loopback interface can reach the admin sign-in and the statistics service. The PIN verifier uses salted scrypt. Five failed attempts trigger a shared five-minute cooldown. Sessions last 15 minutes and reside in memory.

## Enable a TLS endpoint

By default the engine runs locally with no active clients, no public listeners and no subscription port. Monitoring and inbound creation work immediately. Before enabling a client, provision a trusted, unexpired PEM certificate chain with a matching DNS name and an unencrypted PEM key. Choose a domain you control pointing to the server. Replace the sample domain and absolute file paths below.

```sh
sudo /opt/nodal/configure-tls.sh node.example.org /path/to/fullchain.pem /path/to/privkey.pem 9443 local
```

The helper checks the certificate name, expiration and key match, copies the files to `/etc/nodal/tls` and restarts Nodal. It does not obtain or renew certificates. Run it again after certificate renewal. Use `0` in place of `9443` to disable subscriptions. The helper overwrites the three listener settings in `/etc/nodal/nodal.conf`. Validate the certificate chain and DNS separately.

1. Open **Inbounds → Create inbound**. Choose a name, protocol, transport and unused TCP port such as 8443.
2. Select **Add client**. Set a name, quota and optional expiration. A zero quota means unlimited. Enable the client and confirm the change. The inbound stays in Waiting until it has an active client.
3. Open the client to inspect or copy its profile. Nodal generates the QR matrix on the server and renders it locally. The optional subscription QR represents an HTTPS URL returning one base64-encoded profile. Keep both private.
4. To allow remote access, rerun the TLS helper using `public` in place of `local`. This binds all active inbounds and the selected HTTPS feed to IPv4 `0.0.0.0`. Allow only the intended TCP ports through your firewall. Nodal makes no firewall changes. The console and statistics listener remain on loopback. Profiles generated in local mode use your configured domain, so they require network access to the corresponding endpoint to work remotely.
5. Test a disposable client first. **Rotate keys** replaces both credentials and invalidates the old subscription. Disabling a client, reaching a quota or passing the expiration date also removes its access. Remove clients before deleting an inbound.

## What this release covers

| Area | Controls |
| --- | --- |
| Inbounds | Create, edit, disable and delete. TLS with TCP, WebSocket or gRPC. Set paths, service names, optional routing sniffing and VLESS TCP Vision. |
| Clients | VLESS, VMess and Trojan credentials, quotas, expiry, counter resets, QR profiles, one-client HTTPS feeds and rotation. |
| Engine | Configuration validation, restart, log level and routing domain strategy. Direct outbound with private destination restrictions. |
| Console | Light, Dark and OLED themes, animated PIN unlock, live Linux counters, traffic history, filtering, pagination and warnings. |

Limits are 128 inbounds and 500 clients per inbound. Use ports 1024–65535. Ports 8765, 18765 and the active subscription port are reserved. One TLS identity is shared across the host. IPv6 listeners, arbitrary outbound editors, automated certificate issuance, multi-profile feeds, account import and full protocol coverage are outside this release. WebSocket and gRPC are compatibility transports supported by this pinned engine. Verify import behavior in your specific client.

Nodal rechecks a configuration revision on each change. It validates the generated configuration before restarting its own engine and attempts to restore the prior configuration on a failed launch. Restarting the engine interrupts existing connections. Changes that do not affect the generated configuration usually avoid a restart. Usage and expiry are sampled about every five seconds. Limits can overshoot, and abrupt process loss or restarts can lose in-flight counters. Use the readings for administration, never billing. If statistics fail, Nodal pauses the engine and attempts recovery. Host totals include virtual interfaces and may count traffic twice.

## Operations

| Resource | Location |
| --- | --- |
| Installed application and engine | `/opt/nodal` |
| Configuration, PIN verifier and certificate copies | `/etc/nodal` |
| Persistent configuration, credentials, subscription tokens and counters | `/var/lib/nodal/state.json` |
| Generated private runtime configuration | `/run/nodal/runtime.json` |
| Admin and statistics sockets | `127.0.0.1:8765` and `127.0.0.1:18765` |

Client secrets and TLS keys are stored on disk. Use restricted permissions, encrypted storage and protected backups. Stop the service before copying the state and configuration directories for a consistent backup. Preserve ownership and permissions on restore. Journal logs may include connection metadata, particularly at debug level. Never publish them unredacted.

```sh
sudo systemctl status nodal.service
sudo systemctl show nodal.service -p MemoryCurrent -p CPUUsageNSec
sudo journalctl -u nodal.service -n 40 --no-pager
sudo ss -ltnp
```

To reset the PIN from an authorized root session, run both commands.

```sh
sudo env -u CREDENTIALS_DIRECTORY /usr/bin/python3 -EsB /opt/nodal/server.py set-pin
sudo systemctl restart nodal.service
```

To stop serving all Nodal traffic while preserving files and configuration, run `sudo systemctl disable --now nodal.service`.

## Validation

The following checks use local fixtures. Node 18+ is needed only for the JavaScript harness. Run as an ordinary user. For the last test select the matching executable on Linux. No production database, credentials or public services are used.

```sh
bash -n install.sh
bash -n configure-tls.sh
python3 -B -m unittest discover -s tests -v
python3 -B tests/integration.py
python3 -B tests/real_core.py ./dist/xray-amd64
```

The engine test creates disposable certificates, starts two loopback processes and uses a test-only route to a local echo socket. It checks authenticated bidirectional traffic and counters for nine protocol and transport combinations, configuration rollback, expiry, QR generation and HTTPS subscription revocation. The console harness uses a simulated DOM. Before production use, verify systemd startup, reboot, the actual DNS and certificate chain, firewall exposure, client import and traffic on a disposable Ubuntu host. The development tests ran on macOS with the corresponding native engine. The included Linux executables were hash-checked, not run on Ubuntu.

## Components

- Xray-core v26.11.9, unmodified Linux AMD64 and ARM64 executables from the [official release](https://github.com/XTLS/Xray-core/releases/tag/v26.11.9). The corresponding source is available from [XTLS/Xray-core at v26.11.9](https://github.com/XTLS/Xray-core/tree/v26.11.9) under the Mozilla Public License 2.0 included in `dist/LICENSE-Xray`. Nodal does not auto-update the engine.
- The offline QR encoder is [Project Nayuki's Python QR Code generator](https://github.com/nayuki/QR-Code-generator/tree/9a217d443937f60cc56c1458c39a211d7f2d3af5/python) with the original MIT license in `qrcodegen.py`.


## Rebuild the installer

In a full Git checkout, run `python3 tools/build_installer.py /tmp/nodal-install.sh`, then `bash /tmp/nodal-install.sh --verify-only`. The builder packages an explicit list of runtime files from the pinned release commit and excludes local changes, credentials, history and tests.
