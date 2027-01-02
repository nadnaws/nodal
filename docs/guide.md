# Nodal server guide

[Install, update or remove Nodal](../README.md) · [Panel access](#reach-the-console) · [Client access](#set-up-client-access) · [Backups](#daily-operations)

## Server menu

Run `sudo nodal`. The six sections show service, Xray and autostart status along with the nearest configured panel or client certificate expiry. These values refresh when you return to the dashboard. Run `sudo nodal certs` for a full certificate check.

Use **← →** to change section, **↑ ↓** to move, **Enter** to open and **Esc** to go back. Press **/** to search across sections. Number shortcuts work from every section. For example, enter **19** then **3** to inspect certificates, pressing Enter after each number. In **10**, select **9** to view the current settings. Use **q** or **0** to exit from the dashboard.

Use `sudo nodal menu --plain` for the classic list. The list also appears automatically for pipes and basic terminals. Set `NO_COLOR` to disable color. Commands, PIN entry and confirmation prompts use the regular terminal. The private recovery URL stays the same when the HTTPS path changes.

| Option | What it does |
| --- | --- |
| 1 | Resume setup, including first VLESS creation when there are no inbounds. |
| 2–5 | Update the complete package including the menu, install a compatible older package or uninstall with either retention or full removal. Updates require a trusted installer and its SHA-256. |
| 6–10 | Change PIN, HTTPS base path or port, reset panel access settings, view settings, manage backups, subscriptions and client visibility. |
| 11–18 | Control the service, restart Xray, check status and logs, manage autostart. |
| 19 | Set up panel or client TLS, inspect or renew certificates, disable panel HTTPS or resume guided setup. |
| 20 | Use a Cloudflare DNS challenge. The Ubuntu Certbot plugin stores a DNS edit token in a root-only file under `/etc/letsencrypt/nodal-dns` for renewal. Restrict the token to the relevant zone. Keep the panel record DNS-only so the allowlist sees the real peer. |
| 21–23 | Choose any IPv4 address or a specific allowlist, manage Nodal TCP rules in active UFW or generate an SSH forwarding command. Option 21 controls panel access only. |
| 24–26 | Try BBR until reboot, manage verified Geo files or run the Ookla CLI if installed. |

## Install from a package

Use an interactive shell on Ubuntu Server 22.04 or 24.04 with systemd 249+, tar, gzip, Bash and coreutils. The installer prepares Python 3, OpenSSL, CA certificates and Certbot before PIN setup. If packages are missing it needs access to Ubuntu mirrors. It enables Universe if APT cannot find Certbot. The Ubuntu Certbot timer is enabled for automatic renewal. An existing Certbot installation is reused. The installer contains Linux AMD64 and ARM64 builds. Check the SHA-256 digest against a trusted copy before running with administrator privileges.

```bash
sudo bash nodal-install-0.9.0.sh
```

From an extracted source archive, use `sudo bash install.sh` instead. To check a self-contained package without installing it, use `bash nodal-install-0.9.0.sh --verify-only`. This tests integrity, not publisher identity. The first installation prompts twice for a six-digit PIN. An upgrade of a marked standalone installation reuses the verifier, settings, client credentials and usage records. Back up before upgrading. A fresh installation starts the service and enables autostart.

After the startup check, the installer offers setup for missing HTTPS and client TLS identities. Rerun `sudo nodal setup` at any time. The panel has its own IP access policy and PIN. Clients use their own ports, even when both services share a certificate. Declining client TLS leaves clients disabled until setup is complete.

Run `sudo nodal` to open the menu. Use `sudo nodal doctor` for a health check or `sudo nodal logs -n 40` if the panel fails to start. The on-disk PIN verifier stays root-owned at mode 0600. Systemd passes a read-only credential to the service user.

## Reach the console

The private recovery endpoint is `http://127.0.0.1:8765/` on the server. For a remote server, run the following on your own computer, replacing the SSH target. Keep the tunnel open and visit `http://127.0.0.1:9876/`. If 9876 is in use, change that local port in both places.

```bash
ssh -NT -o ExitOnForwardFailure=yes -L 127.0.0.1:9876:127.0.0.1:8765 user@server
```

For HTTPS, point the panel domain's A record directly at the server. Use a trusted address for restricted access or `any` for public IPv4 access. Nodal checks the actual peer before the TLS handshake and ignores forwarding headers. Avoid shared proxy or CDN addresses. Keep an SSH session available until you have verified the allowlist.

### Allow any IP on the HTTPS panel

On an existing HTTPS installation with version 0.4.3 or later run `sudo nodal allow any`. Menu 21 accepts the same keyword. To install or upgrade in one step and choose public panel access, run the following in an interactive SSH terminal.

```bash
curl -fsSL https://raw.githubusercontent.com/nadnaws/nodal/main/get.sh | bash -s -- --any-ip
```

On a fresh server this skips the admin IP prompt during HTTPS setup. With an existing HTTPS panel it replaces the source restriction without changing the domain, port, base path, PIN or client settings. A normal upgrade retains existing access settings. A restart ends active panel sessions and may briefly interrupt traffic.

Anyone who can reach the HTTPS port can try the six-digit PIN and trigger a temporary login lockout. Keep the PIN private and difficult to guess. Access still depends on the host and provider firewall. If necessary use menu 22 to add the panel TCP port on active UFW. Nodal does not open ports automatically. To restrict access again, run `sudo nodal allow 192.0.2.74` with your own address. The private recovery console stays on loopback.

### Configure HTTPS manually

Use **one** of these two methods. For public access substitute `--allow any` for the example address.

- Import an existing trusted PEM certificate and unencrypted matching key.

```bash
sudo nodal panel console.example.org /path/fullchain.pem /path/privkey.pem --allow 192.0.2.74
```

- Request a certificate with Certbot. The command accepts the CA terms. Only use it if you agree. Ensure public TCP 80 reaches its standalone challenge listener during issuance and renewals. A web server already using port 80 must use its own certificate workflow instead.

```bash
sudo nodal certbot panel console.example.org --email admin@example.org --allow 192.0.2.74
```

Run `sudo nodal status` and open the printed HTTPS URL, including the configured path. Enter the PIN. For multiple addresses use `--allow 192.0.2.74,198.51.100.0/28`. `sudo nodal allow IP_OR_CIDR` **replaces** the set. `sudo nodal port 55443` changes the HTTPS port. `sudo nodal panel-off` removes the panel TLS copies and disables HTTPS while leaving private access available. Labels in the CLI distinguish panel certificates from client certificates.

Certbot installations register a deploy hook. Verify the host's renewal timer and check `sudo nodal certs`. `sudo nodal renew` requests renewal for managed certificates when due. Manually imported certificate files are copied, so repeat the import after renewal. The administrative service reloads its identity on restart. This interrupts active sessions and may briefly interrupt traffic.

### Cloudflare and panel response time

Run `sudo nodal cloudflare-check` or select **Cloudflare check** under menu 10. The check resolves your HTTPS panel domain and checks one public address with certificate verification. It requests only `/`, without credentials or redirects. A 404 can be normal if you set a private panel path. The result reflects the server’s route. It does not test access from your phone.

[Cloudflare’s standard HTTPS proxy](https://developers.cloudflare.com/fundamentals/reference/network-ports/) does not support Nodal’s default port 54321. If you use that proxy, a supported port such as 8443 must be free on the server and reachable through the firewall. DNS-only records do not have this restriction. Using DNS validation for a certificate does not turn on proxying.

In **Settings → Connection check**, measure five HTTP requests from this browser to the panel. Compare the median, range and successful count. These include panel processing time. If Cloudflare [flags a challenge](https://developers.cloudflare.com/cloudflare-challenges/challenge-types/challenge-pages/detect-response/), reopen the panel and complete the browser check. Use the Ray ID to look up the event. For repeated challenges on another site, [check the browser and contact its owner](https://developers.cloudflare.com/cloudflare-challenges/troubleshooting/challenge-solve-issues/). Nodal has no access to responses from other tabs.

## Set up client access

For a matching hostname, choose **panel** under option 19 → 2, or run `sudo nodal clients-from-panel`. This shares the panel identity with client listeners and follows certificate renewals. The command defaults to loopback and disabled subscriptions. For remote clients, review the firewall and use `sudo nodal clients-from-panel --visibility public --sub-port 9443` to enable both inbound traffic and optional subscriptions. The HTTPS panel keeps its own access policy. To change the linked panel hostname or turn HTTPS off, first select a separate client certificate with option 19 → 2.

For a separate client hostname, choose **certbot** or **import** in option 19 → 2. Start with loopback listeners. The example uses TCP 9443 for optional HTTPS subscriptions. Set the port to 0 to disable them.

```bash
sudo nodal clients node.example.org /path/fullchain.pem /path/privkey.pem 9443 local
```

For a Certbot-managed client identity use `sudo nodal certbot clients node.example.org --email admin@example.org --sub-port 9443 --visibility local`. In the console, create an inbound with an unused port, add a client and choose a share format. A row with no active clients has no listener. Check the generated configuration and verify the intended firewall policy before changing visibility.

`sudo nodal visibility public` exposes the subscription service and inbounds that inherit the default binding on IPv4. Use `sudo nodal visibility local` to return to loopback after clearing explicit non-loopback bindings. Only permit selected traffic ports and transports. The private console stays on loopback. Xray management and statistics use the service-only Unix socket `/run/nodal/xray.sock` (0600). No TCP management port is needed. The installer does not change DNS, SSH or firewall rules.

The supported inbound families are VLESS, VMess, Trojan, Shadowsocks, HTTP, Mixed and Hysteria 2. Choose a compatible transport in the editor. Use Xray JSON when an application cannot represent the selected options in a URI. The console also offers Mihomo YAML on compatible rows. In Settings you can change the feed title, suggested refresh interval, URI encoding and URL path. Changing the path invalidates links at the previous path. Rotate credentials to permanently revoke a token.

### Connection options

Leave advanced fields blank to use the configured domain. **Address** is the DNS name or IP the client connects to. **SNI** is the TLS server name and must match the served certificate. **Host** is the HTTP host for WebSocket, HTTPUpgrade and XHTTP. **Authority** is the gRPC equivalent. The transport determines whether a path or a service name applies. TLS fingerprint and ALPN choices depend on the protocol and transport.

### Client ports

In **Inbounds**, edit the port and save, then refresh the subscription or reimport the new profile in your client. For a first VLESS profile during setup, type a port such as `443` at the creation prompt and confirm with `y`. Answering `y` directly keeps the suggested port (normally `8443`).

All client protocols accept ports 1–65535, including 80 and 443. Choose a free port separate from other inbounds, the panel, the subscription listener and internal ports 8765 and 18765. Panel and subscription ports still start at 1024. Nodal runs as the dedicated service user. systemd grants the service and its children only the additional bind capability, without changing the host's port policy.

- Check existing TCP listeners with `sudo ss -ltnp 'sport = :443'`. If a web server already uses that port, choose a free one. Allow the selected transport and port in your provider and host firewalls.
- Port 80 still uses TLS. An active TCP listener there can prevent standalone Certbot HTTP-01 issuance and renewal. Use DNS validation or another port if renewal depends on HTTP-01.
- When upgrading, run the installer to update the systemd unit as well as the panel. Refresh the browser after the service restarts.

### VLESS latency

Start with VLESS over TCP, TLS and Vision for a direct connection. For repeat connections, try **TLS session resumption** in the connection options with the default fingerprint. It is off by default. Save and reimport the native Xray JSON profile or refresh its subscription. URI and Mihomo exports omit this Xray-specific option. The opt-in Xray JSON client uses Go’s native TLS implementation to cache sessions. Xray calls this fingerprint setting `unsafe`. It controls the choice of TLS library. Certificate verification stays enabled and SNI still has to match.

Session reuse can reduce handshake work. It cannot shorten the network route. Compare the same destination from the same device and network with and without the proxy. Repeat the same client latency test at least ten times per profile. Compare typical and slow responses, failures and performance under load. A client URL test can include DNS, connection setup, the route from the server to the destination and the destination’s own response time.

## Routing

Open **Routing** to edit a draft. **Review** shows what will change before you apply it. Check the draft in **Diagnostics** first. Saving a changed engine configuration can interrupt existing connections. If another session has made a change, refresh and review the current configuration before editing again.

| Preset | What changes |
| --- | --- |
| Balanced | Enables DNS caching and resolver fallback, uses either address family and rotates existing pools by round robin. |
| Low latency | Prefers IPv4 with IPv6 fallback and selects the lowest measured latency in each existing pool. Probes run every 15 seconds. |
| Privacy | Uses DNS over HTTPS, disables resolver fallback and sends failed pools to the blocking outbound. Check the review for changes to resolver overrides and client bypasses. Existing server-side direct rules still apply. |
| Custom | Choose address family and probe interval. Edit the remaining settings in their tabs. |

### Cloudflare WARP

WARP is optional. A standard install or update does not install the Cloudflare client, change host routes or switch your existing clients. Adding the outbound alone also leaves the default direct. Your VLESS address, port, Vision flow, certificate, panel address, SSH and client subscription stay the same. A server routing change can briefly restart Xray.

#### Isolated WARP tunnel

This experimental option sends selected TCP and UDP traffic from Xray over a **local WireGuard link** to an isolated Ubuntu container. The official Cloudflare client runs a full MASQUE tunnel inside it. The host keeps its normal routes and SSH access. A standard update keeps your current routing and Local proxy settings.

1. Check that your server supports Podman, kernel WireGuard, nftables, IPv6, `/dev/net/tun` and outbound UDP. Leave UDP 40001 available on loopback only. No new public port is needed.
2. Run `sudo nodal tunnel setup`. This builds the gateway image, installs its systemd unit and prompts before registering a separate consumer device. A WARP+ key may use another device slot. Enter it only at the hidden prompt. The vendor CLI briefly passes it as an argument visible to privileged process monitors. The host proxy keeps its registration. Zero Trust stays on the Local proxy path.
3. Confirm `sudo nodal tunnel status` reports **ready**. Under **Routing → Outbounds**, add or configure WARP and choose **Tunnel · TCP and UDP**. Start with a single test client. Keep the current rules or select **Include UDP on existing WARP rules**. Review the draft for earlier UDP denies, client scope and rule order, then apply. Unmatched traffic still follows its own rules. DNS and client-side split routes are separate.
4. Enable UDP relay in the client if required. Verify both TCP and UDP from the client. A successful server HTTPS probe alone cannot establish whether an app, cellular carrier or client supports UDP. A UDP/443 deny will still block QUIC until changed.
5. Optional upload shaping requires kernel CAKE. For example, `sudo nodal tunnel upload 38` sets a shared 38 Mbps egress limit on the container’s WARP interface. Use a rate slightly below a repeatable bottleneck, compare loaded latency before and after, and turn shaping off with `sudo nodal tunnel upload 0`. The default is off. This cannot control upstream queues on the phone or home router.

**Monitoring.** The gateway samples an HTTPS trace through the WARP interface every ten seconds. Latency includes DNS, TLS and the HTTP request. Jitter is the mean absolute change between successive successful samples. Failed probes are the share of unsuccessful checks among the last 60 samples, not measured UDP packet loss. The panel and `sudo nodal tunnel status` also report recovery count and shaping errors.

**Failure and rollback.** Matched traffic stops on failed verification. A kernel forwarding lease expires after 30 seconds if monitoring stalls. The gateway makes up to five reconnect attempts with increasing delays and keeps checking for recovery. Existing sessions can still break. For troubleshooting use `sudo journalctl -u nodal-tunnel -n 50`. To revert, restore your previous TCP-only WARP rules and Local proxy mode, verify the host proxy, then run `sudo nodal tunnel stop`. Use `sudo nodal tunnel start` to enable it again. Stopping it while tunnel routes are active blocks those routes.

**Maintenance.** Rerun setup to rebuild the gateway image after an update. The gateway registration and transport keys stay on this host, outside panel backups. After restoring to a fresh server, set up the gateway and run `sudo nodal restart` to load new keys. Until then, tunnel routes stay blocked.

#### Set up the local proxy on Ubuntu

The WARP installer uses [Cloudflare’s signed APT repository](https://developers.cloudflare.com/cloudflare-one/team-and-resources/devices/cloudflare-one-client/download/linux-package-repository/) for Ubuntu 22.04, 24.04 and 26.04 LTS. **Ubuntu 26.10 on x86-64 is experimental.** Cloudflare does not list this release. Setup asks first before using Cloudflare’s 26.04 repository for the client and subsequent updates. Your Ubuntu repositories remain on 26.10. Press Enter to cancel without changes. Leave routing on Direct until verification passes.

1. In an interactive SSH terminal run `sudo nodal warp setup` or choose **10 → WARP outbound → Set up local proxy**. Choose one of the three options below. Allow outbound UDP for MASQUE. Keep TCP 40000 closed to the public.
   - **1 · WARP Free** registers a consumer device. No license or service token is required.
   - **2 · WARP+ Unlimited** registers a consumer device and applies your existing subscription. In the 1.1.1.1 mobile app, open **Settings → Account → Key**. Enter it only at the hidden terminal prompt. Nodal checks that Cloudflare reports an Unlimited account before connecting. A failed activation stops setup. Rerun setup on the consumer proxy to retry. See [Cloudflare’s Linux instructions](https://developers.cloudflare.com/warp-client/get-started/linux/).
   - **3 · Zero Trust** requires a team name and a service token. Follow the [headless enrollment guide](https://developers.cloudflare.com/cloudflare-one/tutorials/deploy-client-headless-linux/). Under **Team & Resources → Devices → Management → Device enrollment permissions**, attach a **Service Auth** policy limited to the token. Give setup your team name without the Cloudflare suffix, Client ID and Client Secret.
2. Review and confirm the installer prompt. Nodal installs the signed headless Cloudflare package and sets up Local proxy mode on `127.0.0.1:40000`. Consumer registration requires accepting Cloudflare’s terms and uses a device slot. Nodal does not store consumer keys in its database or backups. Cloudflare’s CLI takes a key argument which process monitors or other local users may briefly see. Use a trusted host. Never paste keys or registration output into chat.
3. Existing Zero Trust installations and unrelated Cloudflare profiles are left alone. A recognized consumer proxy offers reconnect or WARP+ activation without deleting its registration. If setup stopped after registration, run `sudo warp-cli status` interactively to review any pending terms, then repeat `sudo nodal warp setup`. Nodal can resume a disconnected consumer device in default WARP mode after confirmation. It verifies Local proxy mode before connecting. Do not run `warp-cli connect` in whole-host mode on a remote server. To use an existing managed client, configure [Local proxy mode](https://developers.cloudflare.com/cloudflare-one/team-and-resources/devices/cloudflare-one-client/configure/modes/) with MASQUE and port **40000**. Avoid device-wide tunnel mode on a remote server.
4. Run `sudo nodal warp check` or choose **Routing → Outbounds → Compare exits**. Each comparison sends two HTTPS requests to Cloudflare trace. Expect WARP off for the host, WARP on for the local proxy and different public addresses. The countries are IP geolocation estimates. The timing covers one HTTPS request per path. The panel does not retain comparison addresses in history, reports or backups.
5. If verification fails, keep routing direct. Check `warp-cli status`, `warp-cli settings` and `sudo systemctl status warp-svc`. Enrollment can take time. Check port availability and outbound UDP. For WARP+ confirm the subscription and device limit. For Zero Trust confirm the team, enrollment policy and token expiration. Repeat the check after correcting the cause. Never share enrollment credentials or unredacted logs.

#### Choose which traffic uses WARP

1. Open **Routing → Outbounds → Add WARP** or **Configure WARP** for an existing outbound. Adding only the outbound leaves the routing rules unchanged.
2. For hybrid routing, choose **Selected clients** or **Selected domains** under **TCP routing**. Client selection covers the chosen clients even when the destination hostname is unavailable. Domain matching needs a hostname from the client or inbound sniffing. A connection by IP can miss a domain rule.
3. To send everything else over WARP, choose **All remaining TCP**. Earlier matches always win. Narrowing a final WARP rule to selected traffic leaves other TCP on Direct. If another catch-all rule prevents this change, review **Rules** first. The **Rules** tab also supports specific inbound, IP and port matches.
4. Keep **Privacy mode** enabled for fail-closed TCP routing. A failed WARP connection or full queue then blocks the matched request. Direct fallback is a separate opt-in on a new rule and can expose the VPS IP during startup or an outage. Existing fallback policies survive an update. Enabling privacy converts WARP-only pool fallbacks to deny. Mixed pools require manual review.
5. Unmatched UDP, including QUIC, can still go direct. **Block matching UDP** adds a deny rule for the chosen scope and can break apps that need UDP. Earlier rules, DNS, other clients, unmatched traffic and traffic bypassing Nodal remain separate. Privacy mode applies only to TCP connections that actually match WARP rules.
6. Check the draft in **Diagnostics**, then **Review changes → Apply routing**. Reconnect the client and compare a matched and an unmatched destination. For example, check [Cloudflare trace](https://www.cloudflare.com/cdn-cgi/trace) through two different profiles if routing by client. The server exit comparison alone cannot verify a browser's route.

#### Protect WARP from excessive streams

Nodal shares one authenticated loopback relay across all clients using the WARP outbound. Other programs that contact port 40000 directly, including standalone exit checks, are outside this limit.

- **Regular stream limit** sets the usual capacity. Under sustained demand Nodal can admit four more streams at a time up to **Adaptive maximum**. The regular limit accepts 4–128. The adaptive maximum accepts any integer from that limit through 1,000. The default is **32–48**. Updates preserve saved limits. Set both values equal for a strict cap. Changing only the stream limits or recovery keeps Xray and active connections running. Lower limits take effect as existing connections finish.
- **`sudo nodal warp max 1000`** sets only the adaptive maximum on an existing WARP outbound. Verify with `sudo nodal warp stats`. The relay grows gradually as new requests arrive. Cloudflare may refuse streams or disconnect at a lower count. Check `sudo nodal warp health` for `StreamLimitHit`. To restore the stock maximum when the base is 32, run `sudo nodal warp max 48`.
- **Automatic recovery** uses a single local SOCKS probe after a failed greeting or three interrupted CONNECT replies within five seconds. The first retry starts after 150 ms and subsequent intervals grow to one second. New requests can wait up to four seconds in a first-in, first-out queue for admission and a successful greeting. The queue holds up to the adaptive maximum or 128 pending requests, whichever is lower. Once Nodal sends a CONNECT, it never retries that request. A real tunnel failure can interrupt existing streams. Cloudflare’s daemon controls the tunnel.
- **After an outage**, Nodal reduces new admissions under load and pauses bursts for 30 seconds after the listener responds. Failure during a burst reduces the ceiling for future bursts. If your journal still shows `StreamLimitHit`, reduce both limits.
- **`sudo nodal warp stats --watch`** shows the current guard counters every two seconds. Omit `--watch` for a single reading. Rescued counts successful CONNECT replies after queueing or a greeting retry. Rejections count attempts denied by the guard, including expired waits. The last-minute count covers the latest 60 seconds. Totals reset when the guard restarts.
- **Live proxy** shows pressure and recovery in the panel. SOCKS latency measures the last successful proxy connection setup. Ready means the local SOCKS endpoint responded. Run `sudo nodal warp check` to confirm the actual HTTPS exit.
- **`sudo nodal warp health`** shows local listener state, established connections from all processes, and recent journal counts without exposing account keys or addresses from the logs. Counts cover up to 2,000 messages in ten minutes. Several disconnect messages can refer to one incident. Check these alongside the panel counters.

Cloudflare documents a [10-second request timeout](https://developers.cloudflare.com/cloudflare-one/team-and-resources/devices/cloudflare-one-client/configure/modes/) in local proxy mode. Test long transfers. A particular country, lower latency and fewer challenges are not guaranteed.

To revert, remove the WARP rules and any UDP block or failover group you added, remove the WARP outbound, then review and apply. Check the direct exit before stopping the proxy. Cloudflare is a separate system service. Its registration, Zero Trust enrollment file (when used) at `/var/lib/cloudflare-warp/mdm.xml`, packages and APT source are outside Nodal backups and survive Nodal removal. Revoke unused service tokens in Cloudflare and manage the client separately. On a new host provision the proxy before restoring WARP rules.

### Routes and failover

1. In **Outbounds**, add an independent HTTP or SOCKS5 exit you control, or a direct exit with a different IP preference. Adding two identical direct exits does not provide independent paths.
2. Add a balancer, select the exits and choose a strategy. Choose a fallback outside the pool. Lowest latency defaults to blocking until a healthy path is available. Random and round robin use health checks when a fallback is configured.
3. In **Rules**, route a domain, network, port, protocol, inbound or client to the balancer. Combine conditions to narrow a match. The built-in private network block runs first, then the first matching enabled rule wins. Drag the handle or use the arrows to reorder. Unmatched traffic uses the server’s internet connection.
4. In **Diagnostics**, enter an example destination. Select the client if relevant. Simulation uses a temporary Xray process with no public listener, no outbound connections and no DNS lookup. Enter the resolved IP to test IP-based matches. The result shows the selected pool or outbound. Live pool choice, DNS results and final connection checks can change the outcome. Conflict checks highlight known overlaps and shadowed rules. They do not prove that every combination of Geo datasets and conditions is reachable.

New names match a domain and its subdomains by default. Choose **Exact name only** for a single host. Old unprefixed entries keep Xray’s substring behavior until you change them. An explicit `domain:example.org` or `full:example.org` takes priority. A domain rule needs a domain from the client or a compatible sniffing setting on the inbound.

**Overview** reports server-side outbound byte counts, rates, latency and failed checks observed during the service lifetime. Active monitoring sends HTTPS requests through monitored exits to `https://www.google.com/generate_204`. Manual outbound checks use a fixed HTTPS address at Cloudflare (1.1.1.1 or its IPv6 equivalent). Different endpoints can produce different timings. These checks measure the server’s path and do not include the link from your phone to Nodal.

### Sticky latency

Choose **Sticky latency** for a pool with independent exits. Nodal holds one healthy exit for the whole pool, including new connections from different clients. By default, an alternative must be at least 25 ms faster after a 120-second cooldown. A failed member can be replaced on the next monitor update even during cooldown. The monitor reads Xray observations every five seconds. The configured probe interval affects how quickly a failure is detected. Stale observations release the selection to native lowest-latency routing. Without a configured fallback the pool defaults to blocking. Existing streams cannot move between exits.

### Inbound TCP quality

On **Overview** and **Inbounds**, the RTT beside an active TCP inbound is the mean smoothed round-trip time across its open TCP sockets. Select the inbound for a snapshot or open **Routing → Network health** for live readings. Nodal samples Linux socket statistics on demand, at most once every five seconds while the same listeners are active. It keeps aggregate values in memory without client addresses or browsing history.

- **RTT** covers the connecting peer to this server. A relay can be the peer. DNS, application response time and the server’s onward route are separate measurements.
- **Retransmits** counts retries over the lifetime of currently open sockets. A closing socket can lower the total. This count cannot tell you a packet loss percentage.
- **In recovery** counts sockets showing loss, retransmission or congestion signals. **Window** is the average congestion window in TCP segments.
- Idle, inactive, UDP-only and unavailable readings are distinct from a zero latency reading. Kernel restrictions can prevent measurement without affecting traffic.

The dashboard fetches one inventory when it opens. Subsequent automatic refreshes request changed counters and new chart points. Configuration revisions trigger a full inventory refresh. A missing chart timestamp triggers a history refresh.

### Adaptive DNS

1. Open **Routing → DNS → Edit DNS**. Add at least two distinct default resolvers of the same transport, enable fallback and **Adaptive DNS recommendations**, then review and apply the draft.
2. In **Network health**, run three checks within 15 minutes or configure five-minute automatic checks. These queries use the saved resolvers.
3. If an alternative qualifies, choose **Use suggested order**. Review the DNS draft and apply it when convenient. Changing the runtime DNS configuration may restart Xray.

A candidate must pass three checks. Nodal compares average latency plus jitter and keeps a healthy incumbent unless a candidate scores at least 10 ms better and wins at least two checks. Repeated failures or an unhealthy status remove that margin. The order preserves HTTPS and UDP positions, domain-specific rules and pinned defaults. Neither checks nor recommendations silently switch resolvers.

### Network health

Open **Routing → Network health → Check now**. Nodal asks each distinct saved public resolver for the A record of `example.org`. It also measures TCP connect time, the TLS handshake and a complete HTTPS HEAD request to `one.one.one.one` separately over IPv4 and IPv6. This compares direct server paths. An IPv6 failure can mean that the server has no IPv6 route. An empty DNS list means no explicit resolver is configured. Outbound results come from the separate manual and balancer checks described above.

Use **Configure** and apply the draft to enable checks every five minutes. Automatic checks start disabled and pause with the engine. No setting is automatically changed by a benchmark. The latest 12 checks per resolver and address family and 24 checks per exit stay in memory. Success is the fraction of completed checks that succeeded. Jitter is the average absolute change in measured latency. Failures never count as zero time. Two consecutive failures or a success rate under 80% after five checks flags a path or resolver as unhealthy.

**Download report** saves a JSON snapshot with timings, failure counts, address families, timestamps and the Nodal version. Numbers replace resolver and outbound labels. No client names, IP addresses, credentials, request destinations or settings are exported.

### Client activity and rollback

Open a client to review its recent traffic. Each window groups positive byte samples separated by less than 60 seconds. These are estimates of activity, not a count of sockets. Nodal keeps up to 12 windows for each of the 2,048 most recently active clients in memory. A restart clears the windows. Credentials, sites visited and device IPs are excluded. Profile checks run before sharing, bulk export and subscription delivery. Check the transport advice after importing into Shadowrocket, particularly Vision flow, SNI and WebSocket Host. A share URI cannot carry the split routing policy.

Under **Activity → Configuration changes**, review and roll back an edit to panel preferences, routing, an inbound or a client. This replaces later edits within the same scope and can interrupt service. Nodal checks the current revision and validates the restored settings against current records before applying them. Credentials, current usage and first-use dates are preserved. Creation, deletion, credential rotation and counter resets are history only. Removing a record discards its snapshots.

The journal is part of the private state and backups. It retains up to 30 changes within 1 MiB. Oversized snapshots are history only. Keep a pre-upgrade backup if you may need to reinstall an older build.

### DNS and split tunneling

Use **DNS** to configure public resolver IPs, static hosts, caching and domain-specific resolvers. The supported DNS over HTTPS endpoints use `/dns-query` at 1.1.1.1, 8.8.8.8 and 9.9.9.9. With fallback off, only the first applicable resolver is used. The resolver test asks for an A record for `example.org`. DNS preferences apply to lookups made by Xray on the server. Device-side lookups depend on the client app.

Under **Rules → Split tunneling**, enter domains or IP networks that should connect directly from the client. These destinations see the client’s own IP. The setting applies to all newly exported Xray JSON and Mihomo profiles, including refreshed subscriptions. Reimport an older saved profile to pick it up. Plain URI links cannot encode these rules. An IP exception matches a supplied IP destination without resolving domain requests just to check the list.

### Optional automatic Geo updates

Use `sudo nodal geo update --yes` for an immediate check. Use `sudo nodal geo enable --yes` for daily checks near midnight server time, with up to an hour of jitter and catch-up after downtime. Check `sudo nodal geo status` or **Diagnostics**. Use `sudo nodal geo disable --yes` to stop scheduling and keep the files.

Nodal checks the published immutable releases of [V2Fly GeoIP](https://github.com/v2fly/geoip/releases) and [Domain List Community](https://github.com/v2fly/domain-list-community/releases). It verifies sizes and SHA-256 digests, then tests the staged data and saved Geo selectors in Xray. A change to a dataset referenced by saved rules may restart Nodal. A failed apply restores the previous files. Keep scheduling off for custom datasets that should never be replaced.

## Engine updates and accounting

Nodal reports when an update applied live or required an Xray restart. It can bring one additional VLESS over TCP and TLS listener online while other listeners and settings remain unchanged. It checks for an occupied port before sending the live update. An uncertain response falls back to a full restart. Adding clients to a running, supported inbound and deleting an individual client can preserve other connections. Removing a client live denies new authentication. Already established streams may finish. To terminate them immediately, select **Restart Xray to end all active connections now** during deletion. This also disconnects other clients. Changes to active limits that revoke access, expiry, credential rotation, removing the last active account, transport changes and uncertain API responses can require a full restart.

The engine samples cumulative counters every five seconds. On Ubuntu 24.04 with the optional distribution package `python3-grpcio`, it reuses a local gRPC connection. On Ubuntu 22.04 with Python 3.10, or if that package is unavailable, it uses the bundled Xray command over the same private socket. First use, quota-bearing traffic and scheduled resets are saved at sample time. Unlimited traffic is checkpointed every 30 seconds and on orderly shutdown or an edit. An abrupt shutdown can lose the latest uncheckpointed usage. A backup of the state file includes the last checkpoint.

The SNI suggestions come from the installed client certificate. Keep SNI blank to use the configured TLS domain, or select a covered DNS name. A wildcard covers one label. The TLS server identity is verified when saving a custom name. The bundled Xray rejects the removed `allowInsecure` option.

## Daily operations

| Task | Command or panel location |
| --- | --- |
| Inspect health, listeners and certificates | `sudo nodal status`, `sudo nodal doctor`, `sudo nodal certs` |
| Control the service | `sudo nodal start`, `sudo nodal stop`, `sudo nodal restart`, `sudo nodal enable`, `sudo nodal disable` |
| Restart the traffic process | `sudo nodal restart-xray` or the Xray page |
| Rotate access | `sudo nodal reset-pin` invalidates sessions. Rotate individual clients on Inbounds. |
| Review activity | Panel activity shows recent operations since startup. `sudo nodal logs -f` follows the system journal. |
| Configure subscriptions | `sudo nodal subscriptions 9443` or `sudo nodal subscriptions 0` |
| Back up and restore | `sudo nodal backup`, `sudo nodal backups`, `sudo nodal restore /absolute/backup.json --yes` (replace the path) |
| Manage optional routing data | `sudo nodal geo status`, `sudo nodal geo install geoip /absolute/geoip.dat --sha256 HEX --yes`. Use `geosite` for domain data. |
| Apply a trusted local upgrade | `sudo nodal update /absolute/nodal-install-0.9.0.sh --sha256 HEX --yes`. Replace `HEX` with the trusted installer digest. |
| Remove the program and service | `sudo nodal uninstall --yes` retains data, settings, account, optional databases and backups for reinstallation. Review Certbot hooks separately. |

Backups contain the PIN verifier, client secrets, state, settings and TLS private keys in recoverable form. Keep them root-owned, mode 0600, and encrypt off-host copies. Restore replaces the current data and saves a pre-restore backup. Keep the original Geo files and any Certbot account and renewal data separately. Avoid sharing logs or exported links publicly.

## Full uninstall for a clean installation

**Permanent removal creates no backup.** On 0.4.2 or newer, choose option 5 and type `PURGE`, or run this command.

```bash
sudo nodal uninstall --purge --yes
```

If the installed CLI predates 0.4.2 or you already removed the program and kept the data, use the standalone purge script. Review the script before running it as root.

```bash
curl -fsSL https://raw.githubusercontent.com/nadnaws/nodal/main/purge.py | sudo /usr/bin/python3 -I - --yes
```

This removes the service, its dedicated account, program files, PIN, clients, usage, settings, default backups, local keys and certificates. It also cleans up Certbot lineages with Nodal’s deployment hook and unused Nodal DNS credential files, removes tagged active UFW rules except SSH listeners, and restores runtime BBR settings when they still match Nodal’s changes. Check that other services do not depend on those certificates first.

Shared software, external certificate originals, custom backups outside Nodal directories, system journals, provider DNS records and cloud tokens at the provider stay intact. Run the installer again to choose a new PIN. To keep the data instead, run `sudo nodal uninstall --yes`.

## How the console works

- Use the floating navigation bar to switch between Overview, Inbounds, Clients, Routing, Xray and Activity. On phones it sits at the bottom. The gear opens Settings. The appearance button switches between Light, Dark and OLED. Search (Ctrl/⌘ K) finds commands, inbounds and client names.
- Expand an inbound to manage individual clients or use the Clients page to search across all inbounds. Open a traffic chart to inspect historical rates. The Activity page filters and exports recent console actions as JSON.
- The overview samples Linux counters every five seconds. History and activity are memory-only. The client online indicator means recent observed traffic within 60 seconds. Usage-based limits are enforced on polling boundaries.
- Inbounds and clients support quotas, UTC reset schedules, expiry, start after first use, bulk creation, copying, cloning, import and export. Templates create fresh credentials. To preserve credentials use a full backup. Share links, QR codes and subscription URLs are bearer credentials.
- The Routing page edits DNS, static hosts, routing order, outbounds and balancers. The built-in private destination block precedes user rules. Optional Geo matches require the corresponding dataset. The generated preview masks credentials. Applying a changed runtime configuration can disconnect active clients.
- The panel and private endpoint share PIN rate limits and session expiry. Five failed attempts within five minutes temporarily prevent login. Sessions expire after 15 minutes by default. Set a 5–60 minute lifetime for new sessions in Settings. Refreshing the page requires a new unlock.
- Runtime files live in `/opt/nodal`. The service runs as `nodal`. Settings and certificates live under `/etc/nodal`, persistent client state under `/var/lib/nodal` and generated process configuration under `/run/nodal`.

## Validation and scope

Use `python3 -B -m unittest discover -s tests -v` for unit tests and `python3 -B tests/integration.py` for the HTTP and Node harness. Set `NODAL_CHROME=1` for browser navigation and layout checks. On Linux AMD64, run `python3 -Bu tests/real_core.py ./dist/xray-amd64` for loopback transport tests with disposable keys. The system-level acceptance script is restricted to empty GitHub-hosted VMs because it modifies system services, test DNS entries and the runner's trust store.

This build is independent and uses its own API and file formats. It cannot import another panel's database directly. It does not implement kernel tunnel management, WireGuard peer provisioning, REALITY profiles, directory synchronization or Telegram automation. Firewall controls are limited to Nodal TCP rules on active UFW installations. Public DNS, certificate issuance, provider firewalls and client app compatibility require environment-specific verification.

## Components

- Xray-core v26.11.9, unmodified Linux AMD64 and ARM64 executables from the [official release](https://github.com/XTLS/Xray-core/releases/tag/v26.11.9). The corresponding source is available from [XTLS/Xray-core at v26.11.9](https://github.com/XTLS/Xray-core/tree/v26.11.9) under the Mozilla Public License 2.0 included in `dist/LICENSE-Xray`. Nodal does not auto-update the engine.
- The offline QR encoder is [Project Nayuki's Python QR Code generator](https://github.com/nayuki/QR-Code-generator/tree/9a217d443937f60cc56c1458c39a211d7f2d3af5/python) with the original MIT license in `qrcodegen.py`.


## Rebuild the installer

From a full Git checkout run `python3 tools/build_installer.py /tmp/nodal-install.sh`. The builder uses an explicit runtime file list from the current committed Git tree and excludes working changes, credentials, history and tests.
