# Nodal Standalone 0.4.0

Nodal manages one Ubuntu host. The PIN console, client records, traffic accounting, HTTPS subscriptions, TLS setup and service controls are native Nodal components. A bundled Xray-core process handles network traffic. No external dashboard or database server is required.

## Install

Use an interactive shell on Ubuntu Server 22.04 or 24.04 with systemd 249+, Python 3.10+, OpenSSL, CA certificates, tar, gzip, Bash and coreutils. The installer contains Linux AMD64 and ARM64 builds. Check the SHA-256 digest against a trusted copy before running with administrator privileges.

```bash
sudo bash nodal-install-0.4.0.sh
```

From an extracted source archive, use `sudo bash install.sh` instead. To check a self-contained package without installing it, use `bash nodal-install-0.4.0.sh --verify-only`. This tests integrity, not publisher identity. The first installation prompts twice for a six-digit PIN. An upgrade of a marked standalone installation reuses the verifier, settings, client credentials and usage records. Back up before upgrading. A fresh installation starts the service and enables autostart.

Run `sudo nodal` to open the menu. Use `sudo nodal doctor` for a health check or `sudo nodal logs -n 40` if the panel fails to start. The on-disk PIN verifier stays root-owned at mode 0600. Systemd passes a read-only credential to the service user.

## Reach the console

The private recovery endpoint is `http://127.0.0.1:8765/` on the server. For a remote server, run the following on your own computer, replacing the SSH target. Keep the tunnel open and visit `http://127.0.0.1:9876/`. If 9876 is in use, change that local port in both places.

```bash
ssh -NT -o ExitOnForwardFailure=yes -L 127.0.0.1:9876:127.0.0.1:8765 user@server
```

For HTTPS, point the panel domain's A record directly at the server. Replace all example values, especially the administrator's public IPv4 address. Allow TCP 54321 only from trusted addresses in your provider and host firewalls. Nodal checks the actual peer before the TLS handshake and ignores forwarding headers. Avoid shared proxy or CDN addresses. Keep an SSH session available until you have verified the allowlist.

Use **one** of these two methods.

- Import an existing trusted PEM certificate and unencrypted matching key.

```bash
sudo nodal panel console.example.org /path/fullchain.pem /path/privkey.pem --allow 192.0.2.74
```

- Request a certificate with Certbot. The command accepts the CA terms. Only use it if you agree. Install Certbot first and ensure public TCP 80 reaches its standalone challenge listener during issuance and renewals. A web server already using port 80 must use its own certificate workflow instead.

```bash
sudo apt-get install certbot
sudo nodal certbot panel console.example.org --email admin@example.org --allow 192.0.2.74
```

Open `https://console.example.org:54321/` and enter the PIN. For multiple addresses use `--allow 192.0.2.74,198.51.100.0/28`. `sudo nodal allow IP_OR_CIDR` **replaces** the set. `sudo nodal port 55443` changes the HTTPS port. `sudo nodal panel-off` removes the panel TLS copies and disables HTTPS while leaving private access available. Labels in the CLI distinguish panel certificates from client certificates.

Certbot installations register a deploy hook. Verify the host's renewal timer and check `sudo nodal certs`. `sudo nodal renew` requests renewal for managed certificates when due. Manually imported certificate files are copied, so repeat the import after renewal. The administrative service reloads its identity on restart. This interrupts active sessions and may briefly interrupt traffic.

## Set up client access

Client traffic uses a separate domain and certificate configuration. Start with loopback listeners. The example uses TCP 9443 for optional HTTPS subscriptions. Set the port to 0 to disable them.

```bash
sudo nodal clients node.example.org /path/fullchain.pem /path/privkey.pem 9443 local
```

For a Certbot-managed client identity use `sudo nodal certbot clients node.example.org --email admin@example.org --sub-port 9443 --visibility local`. In the console, create an inbound with an unused port, add a client and choose a share format. A row with no active clients has no listener. Check the generated configuration and verify the intended firewall policy before changing visibility.

`sudo nodal visibility public` exposes the subscription service and inbounds that inherit the default binding on IPv4. Use `sudo nodal visibility local` to return to loopback after clearing explicit non-loopback bindings. Only permit selected traffic ports and transports. Keep the private console and core statistics port 18765 off public interfaces. The installer does not change DNS, SSH or firewall rules.

The supported inbound families are VLESS, VMess, Trojan, Shadowsocks, HTTP, Mixed and Hysteria 2. Choose a compatible transport in the editor. Use Xray JSON when an application cannot represent the selected options in a URI. The console also offers Mihomo YAML on compatible rows. In Settings you can change the feed title, suggested refresh interval, URI encoding and URL path. Changing the path invalidates links at the previous path. Rotate credentials to permanently revoke a token.

## Daily operations

| Task | Command or panel location |
| --- | --- |
| Inspect health, listeners and certificates | `sudo nodal status`, `sudo nodal doctor`, `sudo nodal certs` |
| Control the service | `sudo nodal start`, `stop`, `restart`, `enable`, `disable` |
| Restart the traffic process | `sudo nodal restart-xray` or the Xray page |
| Rotate access | `sudo nodal reset-pin` invalidates sessions. Rotate individual clients on Inbounds. |
| Review activity | Panel activity shows recent operations since startup. `sudo nodal logs -f` follows the system journal. |
| Configure subscriptions | `sudo nodal subscriptions 9443` or `sudo nodal subscriptions 0` |
| Back up and restore | `sudo nodal backup`, `sudo nodal backups`, `sudo nodal restore /absolute/backup.json --yes` |
| Manage optional routing data | `sudo nodal geo status`, `sudo nodal geo install geoip /absolute/geoip.dat --sha256 HEX --yes`. Use `geosite` for domain data. |
| Apply a trusted local upgrade | `sudo nodal update /absolute/nodal-install.sh --sha256 HEX --yes` |
| Remove the program and service | `sudo nodal uninstall --yes` retains data, settings, account, optional databases and backups for reinstallation. Review Certbot hooks separately. |

Backups contain the PIN verifier, client secrets, state, settings and TLS private keys in recoverable form. Keep them root-owned, mode 0600, and encrypt off-host copies. Restore replaces the current data and saves a pre-restore backup. Keep the original Geo files and any Certbot account and renewal data separately. Avoid sharing logs or exported links publicly.

## How the console works

- The overview samples Linux counters every five seconds. History and activity are memory-only. The client online indicator means recent observed traffic within 60 seconds. Usage-based limits are enforced on polling boundaries.
- Inbounds and clients support quotas, UTC reset schedules, expiry, start after first use, bulk creation, copying, cloning, import and export. Templates create fresh credentials. To preserve credentials use a full backup. Share links, QR codes and subscription URLs are bearer credentials.
- The Xray page edits DNS, static hosts, routing order, outbounds and balancers. The built-in private destination block precedes user rules. Optional Geo matches require the corresponding dataset. The generated preview masks credentials. Applying a changed runtime configuration can disconnect active clients.
- The panel and private endpoint share PIN rate limits and session expiry. Five failed attempts within five minutes temporarily prevent login. Sessions expire after 15 minutes by default. Set a 5–60 minute lifetime for new sessions in Settings. Refreshing the page requires a new unlock.
- Runtime files live in `/opt/nodal`. The service runs as `nodal`. Settings and certificates live under `/etc/nodal`, persistent client state under `/var/lib/nodal` and generated process configuration under `/run/nodal`.

## Validation and scope

Use `python3 -B -m unittest discover -s tests -v` for unit tests and `python3 -B tests/integration.py` for the HTTP and Node harness. Set `NODAL_CHROME=1` for browser navigation and layout checks. On Linux AMD64, run `python3 -Bu tests/real_core.py ./dist/xray-amd64` for loopback transport tests with disposable keys. The system-level acceptance script is restricted to empty GitHub-hosted VMs because it modifies system services, test DNS entries and the runner's trust store.

This build is independent and uses its own API and file formats. It cannot import another panel's database directly. It does not implement kernel tunnel management, WireGuard peer provisioning, REALITY profiles, directory synchronization, Telegram automation or host firewall management. Public DNS, certificate issuance, provider firewalls and client app compatibility require environment-specific verification.

## Components

- Xray-core v26.11.9, unmodified Linux AMD64 and ARM64 executables from the [official release](https://github.com/XTLS/Xray-core/releases/tag/v26.11.9). The corresponding source is available from [XTLS/Xray-core at v26.11.9](https://github.com/XTLS/Xray-core/tree/v26.11.9) under the Mozilla Public License 2.0 included in `dist/LICENSE-Xray`. Nodal does not auto-update the engine.
- The offline QR encoder is [Project Nayuki's Python QR Code generator](https://github.com/nayuki/QR-Code-generator/tree/9a217d443937f60cc56c1458c39a211d7f2d3af5/python) with the original MIT license in `qrcodegen.py`.


## Rebuild the installer

From a full Git checkout run `python3 tools/build_installer.py /tmp/nodal-install.sh`. The builder uses an explicit runtime file list from the current committed Git tree and excludes working changes, credentials, history and tests.
