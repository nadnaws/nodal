"""Offline preflight and transport-specific import advice."""
import re
from engine import profile_names, require


def preflight(store, row, user):
    normalized = {}
    store._connection(normalized, row)
    address,sni = profile_names(row, store.domain)
    require(store.domain and address and sni and profile_names(normalized, store.domain)==(address,sni),
            'Check the server address and TLS name before exporting.')
    require(all(row.get(k,v)==v for k,v in normalized.items()),
            'Save the transport settings again before exporting.')
    pattern = (r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}'
               if row['protocol'] in ('vmess','vless') else r'[A-Za-z0-9_-]{32}')
    require(re.fullmatch(pattern,user.get('secret') or '') and
            re.fullmatch('[A-Za-z0-9_-]{43}',user.get('token') or ''),
            'Rotate the client credentials before exporting.')


def advice(row, domain, cfg):
    net,protocol = row['network'],row['protocol']
    address,sni = profile_names(row,domain)
    level,tips = 'check',[]
    if not domain:
        level,note = 'limited','Set up client TLS before sharing.'
    elif protocol=='shadowsocks':
        level,note = 'limited','Use Xray JSON for Shadowsocks with a TLS wrapper.'
        tips.append('A plain Shadowsocks import can drop the outer TLS and transport settings.')
    elif net in ('kcp','xhttp','httpupgrade') or row.get('multiMode'):
        level,note = 'limited','Prefer Xray JSON to preserve this transport.'
        tips.append('Verify transport support in the receiving app before using a share link.')
    elif net=='hysteria':
        note = 'Hysteria 2 needs UDP and TLS 1.3 along the path.'
        tips.append('Try a separate VLESS TCP profile if the network blocks UDP.')
    elif protocol in ('http','mixed'):
        note = 'Configure an HTTPS proxy. This link contains a username and password.'
    elif net=='ws':
        note = 'Check the WebSocket path and Host after importing into Shadowrocket.'
    elif net=='grpc':
        note = 'Check gRPC service name, authority and HTTP/2 after import.'
    elif protocol=='vless':
        level,note = 'recommended','Shadowrocket · Import the VLESS link or scan its QR code.'
        tips.append('Confirm that flow is xtls-rprx-vision.' if row.get('vision')
                    else 'Leave flow empty. This TCP profile uses regular TLS.')
    else:
        note = 'Check that the imported TCP profile has TLS enabled.'
    if domain and address!=sni:
        tips.append('Keep the dial address and TLS server name separate. Leave certificate checks enabled.')
    if row.get('sessionResumption'):
        tips.append('TLS session resumption is an Xray JSON setting. The URI does not carry it.')
    if any(cfg.get('split',{}).values()):
        tips.append('Split rules are included in Xray JSON and compatible Mihomo profiles only.')
    if row.get('fingerprint') or row.get('alpn'):
        tips.append('Verify that the app retained the configured TLS options after import.')
    return dict(level=level,note=note,tips=tips)
