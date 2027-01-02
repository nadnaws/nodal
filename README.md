# Nodal

Manage Xray on one Ubuntu server. Create profiles, share QR codes and [test routing rules](docs/guide.md#routing) from a PIN-protected web panel. [Check network health](docs/guide.md#network-health) or [roll back a settings change](docs/guide.md#client-activity-and-rollback).

[Install](#install) · [Update](#update) · [Reinstall](#reinstall) · [Uninstall](#uninstall) · [Server guide](docs/guide.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/overview-dark.png">
  <img alt="Nodal overview with live upload and download rates, server resources and inbound traffic" src="docs/screenshots/overview-light.png">
</picture>

[Light overview](docs/screenshots/overview-light.png) · [Dark overview](docs/screenshots/overview-dark.png) · [Inbounds](docs/screenshots/inbounds.png) · [Clients](docs/screenshots/clients.png)

## Install

SSH into **Ubuntu 22.04 or 24.04** (AMD64 or ARM64) with systemd, `curl` and sudo access. The [installer](get.sh) fetches `main` and sets up dependencies, including Certbot.

```bash
curl -fsSL https://raw.githubusercontent.com/nadnaws/nodal/main/get.sh | bash
```

1. Set a six-digit PIN. Keep port **54321** for HTTPS.
2. Choose **1** for Let’s Encrypt. Point your domain’s A record at the server first and allow TCP **80** for issuance and renewal. Choose **0** instead for [private SSH access](docs/guide.md#reach-the-console).
3. For HTTPS, enter a trusted admin IP or `any` to allow all IPv4 addresses. With `any`, everyone who can reach the panel can try your PIN.
4. For remote clients, enable public client access and create the first VLESS profile. Allow the panel and client ports (default TCP **8443** for VLESS) in your firewalls.

Open the exact URL printed by setup. Run `sudo nodal status` to find it again or `sudo nodal setup` to resume setup.

For VLESS on **443**, enter `443` at the first client prompt or edit **Inbounds → Port**. Keep the panel on its own port. [Check port availability and renewal requirements](docs/guide.md#client-ports).

## Check connection quality

Open **Routing → Network health** to see [TCP latency and retransmissions](docs/guide.md#inbound-tcp-quality) alongside DNS and server checks. To compare your default resolvers, enable [Adaptive DNS recommendations](docs/guide.md#adaptive-dns) in **Routing → DNS → Edit DNS**. You review each suggested change before applying it.

## Optional Cloudflare WARP

Direct remains the default. To try a different exit for selected TCP connections, follow the [Cloudflare WARP setup guide](docs/guide.md#cloudflare-warp). Run `sudo nodal warp setup` and choose **1** for WARP Free, **2** for WARP+ Unlimited or **3** for Zero Trust. The consumer plans do not need a team or service token. **Routing → Outbounds → Compare exits** checks the host and the local proxy before you apply rules.

For hybrid routing, open **Routing → Outbounds → Configure WARP** and select domains or clients. The default of 32 WARP streams can grow to 48 during bursts. Set **Adaptive maximum** up to 1,000 in the panel or with `sudo nodal warp max NUMBER`. High limits can cause WARP to disconnect. Run `sudo nodal warp stats --watch` to follow the queue, recent rejections and recovery. Privacy mode blocks matched TCP connections if WARP fails. Unmatched traffic and UDP can still use Direct. Run `sudo nodal warp health` to check recent stream-limit errors.

For **TCP and UDP**, the [experimental isolated gateway](docs/guide.md#isolated-warp-tunnel) runs a separate WARP Free or WARP+ client in Podman. Start with `sudo nodal tunnel setup`. You can keep the local proxy while testing. Only rules you review and apply in the panel change the traffic path.

## Update

This backs up your data, installs the latest `main` and restarts the service. Your PIN, clients, usage, certificates and access settings stay in place.

```bash
sudo nodal backup && curl -fsSL https://raw.githubusercontent.com/nadnaws/nodal/main/get.sh | bash
```

Run `sudo nodal doctor` to check the result. [Updating from a local package?](docs/guide.md#daily-operations)

## Reinstall

Run the installer again to repair Nodal or restore it after a regular uninstall. It reuses your saved data.

```bash
curl -fsSL https://raw.githubusercontent.com/nadnaws/nodal/main/get.sh | bash
```

For a **fresh start**, [purge](#permanent-removal) first. Then run the installer again.

## Uninstall

**Keep your data** for a later reinstall. This removes the program and service, creates a backup and retains settings, clients, certificates and the service account.

```bash
sudo nodal uninstall --yes
```

### Permanent removal

**This deletes the PIN, clients, usage, settings, Nodal-managed certificates, service account and local Nodal backups.** Save an encrypted backup off the server first. Check that other services do not rely on the certificates.

```bash
sudo nodal uninstall --purge --yes
```

If the `nodal` command is already gone, use the [standalone cleanup instructions](docs/guide.md#full-uninstall-for-a-clean-installation).

## Server commands

Open the dashboard with `sudo nodal`. Use **← →** to switch sections, **↑ ↓** to move and **Enter** to select. Press **/** to search, or enter a number like **19** for TLS. Use `sudo nodal menu --plain` for the classic list.

| Task | Command |
| --- | --- |
| Open the management menu | `sudo nodal` |
| Check the service and panel URL | `sudo nodal status` |
| Configure domains, TLS and clients | `sudo nodal setup` |
| Allow any IPv4 address on an existing HTTPS panel | `sudo nodal allow any` |
| [Check Cloudflare and panel HTTPS](docs/guide.md#cloudflare-and-panel-response-time) | `sudo nodal cloudflare-check` |
| Check GeoIP and GeoSite updates | `sudo nodal geo status` |
| Inspect certificates | `sudo nodal certs` |
| View recent logs | `sudo nodal logs -n 40` |
| Back up settings and clients | `sudo nodal backup` |

See the [server guide](docs/guide.md) for private access, DNS challenges, custom certificates, client transports, backups and recovery.
