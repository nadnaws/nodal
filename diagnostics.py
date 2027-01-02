"""Read-only routing checks. The simulator has no network listeners or outbound transports."""
import http.client
from collections import OrderedDict
import ipaddress
import secrets
import socket
import struct
import subprocess
import tempfile
import threading
import time
from urllib.parse import urlsplit
from functools import lru_cache

from access import domain_name
from engine import Core, Invalid, client_email, find, integer, now_ms, reason, require

OBSERVE = '/xray.core.app.observatory.command.ObservatoryService/GetOutboundStatus'
SIMULATE = '/xray.app.router.command.RoutingService/TestRoute'
CURL = ['/usr/bin/curl', '-q', '--silent', '--show-error', '--max-time', '4',
        '--noproxy', '', '--proxy', '']


# Only the unsigned and length-delimited wire fields used by the pinned Xray
# observatory and routing command protos. No Python gRPC dependency on Jammy.
def _varint(n):
    data = bytearray()
    while n > 127:
        data.append((n & 127) | 128)
        n >>= 7
    return bytes(data) + bytes([n])


def _field(i, value):
    if isinstance(value, int):
        return _varint(i << 3) + _varint(value)
    if isinstance(value, str):
        value = value.encode()
    return _varint((i << 3) | 2) + _varint(len(value)) + value


def _unpack(data):
    pos = 0
    def number():
        nonlocal pos
        n = 0
        for shift in range(0, 70, 7):
            if pos >= len(data):
                break
            b = data[pos]
            pos += 1
            n |= (b & 127) << shift
            if b < 128:
                return n
        raise ValueError('Malformed response')

    while pos < len(data):
        key = number()
        if key & 7 == 0:
            yield key >> 3, number()
        elif key & 7 == 2:
            size = number()
            if size > len(data) - pos:
                raise ValueError('Truncated response')
            yield key >> 3, data[pos:pos+size]
            pos += size
        else:
            raise ValueError('Unexpected response field')


def _rpc(path, method, message=b''):
    # Use Ubuntu curl's HTTP/2 transport exclusively over the service-owned socket.
    result = subprocess.run([*CURL, '--http2-prior-knowledge', '--unix-socket', str(path),
                             '-H', 'content-type: application/grpc', '-H', 'te: trailers',
                             '--data-binary', '@-', 'http://localhost'+method],
                            input=struct.pack('>BI', 0, len(message))+message,
                            check=True, timeout=5, capture_output=True)
    raw = result.stdout
    if len(raw) < 5 or raw[:5] != struct.pack('>BI', 0, len(raw)-5):
        raise ValueError('Xray did not return a complete RPC result')
    return dict(_unpack(raw[5:]))


def observe(path):
    envelope = _rpc(path, OBSERVE)
    for field, value in _unpack(envelope.get(1, b'')):
        if field != 1:
            continue
        row = dict(_unpack(value))
        if row.get(4) and row.get(6):
            alive = bool(row.get(1))
            yield row[4].decode(), row[6], alive, row.get(2, 0) if alive else None


@lru_cache(maxsize=256)
def _ports(text):
    spans = []
    for item in text.split(','):
        ends = item.split('-')
        lo, hi = int(ends[0]), int(ends[-1])
        spans.append((lo, hi))
    merged = []
    for lo,hi in sorted(spans):
        if merged and lo <= merged[-1][1]+1:
            merged[-1] = (merged[-1][0], max(merged[-1][1],hi))
        else:
            merged.append((lo,hi))
    return merged


def _port_relation(left, right):
    """Compare normalized ranges in one pass, including partially intersecting spans."""
    a, b = _ports(left), _ports(right)
    i, covers, overlap = 0, True, False
    for lo,hi in b:
        while i < len(a) and a[i][1] < lo:
            i += 1
        if i == len(a):
            return False, overlap
        covers &= a[i][0] <= lo and a[i][1] >= hi
        overlap |= a[i][0] <= hi
    return covers, overlap


def _covers(older, newer):
    """Prove inclusion conservatively. Never assume Geo collections are disjoint."""
    for key in ('network','protocol','inboundTag','clients','domain','ip','port'):
        left, right = older.get(key), newer.get(key)
        if not left or (key == 'network' and left == 'tcp,udp'):
            continue
        if not right:
            return False
        if left == right:
            continue
        if key == 'network':
            return False
        if key == 'port':
            if not _port_relation(left, right)[0]:
                return False
        elif key == 'domain':
            names = set(left)
            for entry in right:
                if entry in names:
                    continue
                if not entry.startswith(('domain:', 'full:')):
                    return False
                labels = entry.split(':',1)[1].split('.')
                if not any('domain:'+ '.'.join(labels[k:]) in names for k in range(len(labels)-1)):
                    return False
        elif key == 'ip' and len(left)*len(right) <= 128:
            ranges = [ipaddress.ip_network(n) for n in left if not n.startswith('geoip:')]
            for entry in right:
                if entry in left:
                    continue
                if entry.startswith('geoip:'):
                    return False
                n = ipaddress.ip_network(entry)
                if not any(n.version == a.version and n.subnet_of(a) for a in ranges):
                    return False
        elif not set(right).issubset(left):
            return False
    return True


def warnings(cfg):
    issues, seen = [], []
    for i, rule in enumerate(cfg.get('rules', []), 1):
        if not rule.get('enabled', True):
            continue
        if any(':' not in d for d in rule.get('domain', [])):
            issues.append(f'Rule {i} uses legacy substring matching. Choose domain or exact matching to narrow it.')
        overlap = None
        for j, prev in seen:
            if _covers(prev, rule):
                same = (prev.get('outboundTag'), prev.get('balancerTag')) == (rule.get('outboundTag'), rule.get('balancerTag'))
                label = 'redundant' if same else 'unreachable'
                issues.append(f'Rule {i} is {label}. Rule {j} matches first.')
                break
            if overlap is None:
                partial_ports = ('port' in rule and 'port' in prev
                                 and _port_relation(prev['port'], rule['port'])[1]
                                 and _covers({k:v for k,v in prev.items() if k!='port'}, rule))
                if partial_ports or _covers(rule, prev):
                    overlap = j
        else:
            if overlap is not None:
                issues.append(f'Rules {overlap} and {i} overlap. Rule {overlap} takes priority.')
        seen.append((i,rule))
        if len(issues) >= 40:
            return issues + ['Only the first conflicts are shown.']
    return issues


def _simulate(binary, compiled, context):
    # Replace all destinations with marker tags. TestRoute only matches, never dials.
    # A separate process keeps edits, DNS and balancer state away from the live core.
    rules = []
    for index, rule in enumerate(compiled):
        match = {k:v for k,v in rule.items() if k not in ('outboundTag','balancerTag')}
        rules.append(dict(match, outboundTag='rule'+str(index)))
    rules.append(dict(type='field', network='tcp,udp', outboundTag='default'))
    with tempfile.TemporaryDirectory(prefix='nd-') as temp:
        instance = Core(binary, temp)
        config = dict(log=dict(loglevel='none'), stats={},
                      api=dict(tag='metrics', listen=instance.api_listen, services=['StatsService','RoutingService']),
                      outbounds=[dict(protocol='blackhole', tag='deny')],
                      routing=dict(domainStrategy='AsIs', rules=rules))
        try:
            instance.launch(config)
            response = _rpc(instance.socket_path, SIMULATE, _field(1, context)+_field(2,'outbound'))
            tag = response[12].decode()
            return None if tag == 'default' else int(tag.removeprefix('rule'))
        except (Invalid, OSError, KeyError, ValueError, subprocess.SubprocessError):
            raise Invalid('Simulation failed. Check the selected Geo datasets and engine availability.', 422) from None
        finally:
            instance.stop()


def diagnose(store, data):
    with store.lock:
        cfg = data.get('routing', store.data.get('routing', {}))
        require(type(cfg) is dict)
        state = dict(store.data, routing=cfg)
        compiled = store.config(state)['routing']['rules']
        clients = {c['id']:(r['id'], client_email(c)) for r in state['items'] for c in r['clients']}
        inbound_ids = {r['id'] for r in state['items']}
    issues = warnings(cfg)
    def answer(index, target, reason):
        return dict(index=index, target=target, reason=reason, warnings=issues)
    host, ip = data.get('domain',''), data.get('ip','')
    if not host and not ip and not data.get('port'):
        return answer(None, '', 'Draft checked. Supply a destination to simulate a route.')
    require(isinstance(host,str) and isinstance(ip,str) and '%' not in ip, 'Check the destination.')
    net = data.get('network') or 'tcp'
    require(net in ('tcp','udp'), 'Choose TCP or UDP.')
    protocol = data.get('protocol','')
    require(protocol in ('','tls','http','quic','bittorrent'), 'Unknown protocol.')
    context = _field(2, 2 if net == 'tcp' else 3)
    if data.get('port') not in (None, ''):
        context += _field(6, integer(data['port'],1,65535))
    if protocol:
        context += _field(8, protocol)
    try:
        if host:
            context += _field(7, domain_name(host))
        if ip:
            context += _field(4, ipaddress.ip_address(ip).packed)
    except ValueError:
        raise Invalid('Enter a domain without a URL, or a single IP address.') from None
    inbound, client = data.get('inboundTag',''), data.get('clientId','')
    require(isinstance(inbound,str) and isinstance(client,str))
    if client:
        require(client in clients, 'Choose an existing client.')
        owner, email = clients[client]
        require(not inbound or owner == inbound, 'Client belongs to a different inbound.')
        inbound = owner
        context += _field(9, email)
    if inbound:
        require(inbound in inbound_ids, 'Choose an existing inbound.')
        context += _field(1, inbound)
    if host and not ip and state['prefs']['strategy'] != 'AsIs':
        issues.append('No DNS lookup was made. Supply the resolved IP to include IP rules.')
    index = _simulate(store.core.binary, compiled, context)
    if index is None:
        return answer(None, 'internet', 'No enabled rule matched. The default outbound applies.')
    if index == 0:
        return answer(None, 'deny', 'The built-in private network block takes priority.')
    enabled = [i for i,r in enumerate(cfg.get('rules',[])) if r.get('enabled',True)]
    i = enabled[index-1]
    target = compiled[index].get('outboundTag') or compiled[index]['balancerTag']
    return answer(i, target, f'Rule {i+1} matched first.' + (' Pool selection depends on live health.' if 'balancerTag' in compiled[index] else ''))


def _dns_check(server):
    # Ask for a fixed public A record. Do not follow redirects or trust an arbitrary URL.
    from routing import HTTPS_DNS, address
    question = b'\x07example\x03org\0\0\x01\0\x01'
    msg = secrets.token_bytes(2) + struct.pack('>HHHHH', 256, 1, 0, 0, 0) + question
    if server in HTTPS_DNS:
        url = urlsplit(server)
        conn = http.client.HTTPSConnection(url.hostname, timeout=4)
        try:
            conn.request('POST', url.path, msg, {'Content-Type':'application/dns-message',
                                                'Accept':'application/dns-message'})
            reply = conn.getresponse()
            if reply.status != 200 or reply.headers.get_content_type() != 'application/dns-message':
                raise ValueError
            data = reply.read(65536)
        finally:
            conn.close()
    else:
        address(server, public=True)
        family = socket.AF_INET6 if ':' in server else socket.AF_INET
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            sock.settimeout(4)
            sock.connect((server, 53))
            sock.send(msg)
            data = sock.recv(4096)
    if (len(data) <= len(msg) or data[:2] != msg[:2] or data[12:len(msg)].lower() != question
            or data[2] & 0x82 != 0x80 or data[3] & 15 or data[4:6] != b'\0\1' or data[6:8] == b'\0\0'):
        raise ValueError
    return data


def _outbound_check(row, strategy):
    # Fixed numerical destinations avoid any resolver fallback or arbitrary URL fetch.
    from routing import address
    proxy = ''
    if row['protocol']=='warp':
        from warp import PROXY
        proxy=PROXY
    elif row['protocol'] in ('socks', 'http'):
        address(row['address'], public=True)
        addr = row['address']
        host = '['+addr+']' if ':' in addr else addr
        proxy = ('socks5' if row['protocol']=='socks' else 'http')+'://'+host+':'+str(row['port'])
    else:
        require(row['protocol']=='freedom', 'A blocking outbound cannot be tested.')
    if not strategy.startswith('Force'):
        strategy = row.get('strategy', strategy)
    targets = ['1.1.1.1', '[2606:4700:4700::1111]']
    if strategy in ('ForceIPv6','UseIPv6v4','UseIPv6'):
        targets.reverse()
    if strategy.startswith('ForceIPv') or strategy in ('UseIPv4','UseIPv6'):
        targets = targets[:1]
    for host in targets:
        result = subprocess.run([*CURL, '--proxy', proxy, '--head', '--output', '/dev/null',
                                 '--write-out', '%{http_code}', 'https://'+host+'/'],
                                timeout=5, capture_output=True)
        if result.returncode == 0 and result.stdout[:1] in (b'2', b'3'):
            return
    raise ValueError


def _exits(cfg):
    return [{'tag':'internet','protocol':'freedom'}, {'tag':'deny','protocol':'blackhole'},
            *cfg.get('outbounds', [])]


class RouteMonitor:
    """Service-lifetime totals, with separate probe state for each configured exit."""
    def __init__(self):
        from sticky import StickyRouter
        self.sticky = StickyRouter()
        self.windows = OrderedDict()
        self.rows = {}
        self.exits = {}
        self.last = time.monotonic()
        self.busy = threading.BoundedSemaphore(1)
        self.warp_after = 0

    def _sync(self, cfg):
        exits = {row['tag']:row for row in _exits(cfg)}
        self.rows = {tag:self.rows[tag] if row == self.exits.get(tag) else
                     dict(tag=tag, up=0, down=0, upRate=0, downRate=0,
                          latencyMs=None, alive=None, checkedAt=None, failures=0,
                          history=[], jitterMs=None, successPct=None)
                     for tag,row in exits.items()}
        self.exits = exits

    def traffic(self, uid, stamp, up, delta):
        windows = self.windows.setdefault(uid, [])
        self.windows.move_to_end(uid)
        if len(self.windows) > 2048:
            self.windows.popitem(last=False)
        if not windows or not 0 <= stamp - windows[-1]['end'] < 60:
            windows.append(dict(start=stamp, end=stamp, up=0, down=0))
            del windows[:-12]
        windows[-1]['end'] = stamp
        windows[-1]['up' if up else 'down'] += delta

    def prune(self, rows, rotated):
        live = {u['id'] for row in rows for u in row['clients']}
        for uid in list(self.windows):
            if uid == rotated or uid not in live:
                del self.windows[uid]

    def client_history(self, store, body):
        require(set(body) == {'id', 'client'}, 'Choose a client.')
        with store.lock:
            row = find(store.data['items'], body['id'])
            user = find(row['clients'], body['client'])
            windows = self.windows.get(user['id'], [])
            now = now_ms()
            active = bool(windows and store.core.running() and reason(row, now) == reason(user, now) == 'Active'
                          and 0 <= now-user['lastOnline'] < 60000)
            return dict(active=active, sessions=[dict(w, active=active and i==0)
                        for i,w in enumerate(reversed(windows))])

    def sample(self, cfg, metrics):
        self._sync(cfg)
        now = time.monotonic()
        elapsed = max(.001, now-self.last)
        self.last = now
        for row in self.rows.values():
            row.update(upRate=0, downRate=0)
        for metric in metrics:
            parts = metric['name'].split('>>>')
            if (len(parts)!=4 or parts[0]!='outbound' or parts[1] not in self.rows
                    or parts[2]!='traffic' or parts[3] not in ('uplink','downlink')):
                continue
            row = self.rows[parts[1]]
            key = 'up' if parts[3]=='uplink' else 'down'
            delta = max(0, int(metric['value']))
            row[key] += delta
            row[key+'Rate'] += round(delta/elapsed)

    def _record(self, tag, stamp, alive, latency, manual=False):
        row = self.rows.get(tag)
        if row and (manual or stamp > (row['checkedAt'] or 0)):
            row.update(checkedAt=stamp, alive=alive, latencyMs=latency)
            history = row['history'] = (row['history'] + [
                dict(at=stamp, alive=alive, latencyMs=latency)])[-24:]
            row['successPct'] = round(100 * sum(h['alive'] for h in history)/len(history), 1)
            diffs = [abs(a['latencyMs']-b['latencyMs']) for a,b in zip(history,history[1:])
                     if a['alive'] and b['alive']]
            row['jitterMs'] = round(sum(diffs)/len(diffs), 1) if diffs else None
            if not alive:
                row['failures'] += 1

    def observe(self, store):
        with store.lock:
            core = store.core
            config = core.applied
            child = core.child
            if not core.running() or not config or 'observatory' not in config:
                return
        try:
            events = list(observe(core.socket_path))
        except (OSError, subprocess.SubprocessError, ValueError):
            events = None
        self.sticky.update(store, child, config, events)
        with store.lock:
            if core.applied is config and core.child is child:
                self._sync(store.data.get('routing',{}))
                for args in events or ():
                    self._record(*args)

    def view(self, store):
        from geo_updates import status
        with store.lock:
            self._sync(store.data.get('routing',{}))
            sticky = self.sticky.view(store)
            guard = getattr(store.core,'warp_guard',None)
            warp_view = guard.snapshot() if guard and store.core.running() else None
            rows = [dict(row) for row in self.rows.values()]
            if not store.core.running():
                for row in rows:
                    row.update(upRate=0, downRate=0, alive=None, latencyMs=None)
        geo = status()
        import tunnel
        return dict(outbounds=rows, sticky=sticky, warpGuard=warp_view, warpTunnel=tunnel.status(), geo=dict(enabled=geo['enabled'],updatedAt=geo['lastSuccess']//1000))

    def health_view(self, store):
        with store.lock:
            result = store.health.view(store.data.get('routing', {}))
        result['outbounds'] = self.view(store)['outbounds']
        return result

    def report(self, store):
        # Only measured fields. Never copy settings, addresses or user labels.
        from access import VERSION
        result = self.health_view(store)
        report = dict(version=VERSION, generatedAt=int(time.time()), checkedAt=result['checkedAt'])
        for group in ('dns', 'paths', 'outbounds'):
            report[group] = []
            for i, row in enumerate(result[group], 1):
                public = dict(index=i)
                for key in ('alive','unhealthy','checkedAt','latencyMs','meanMs','tcpMs','tlsMs',
                            'jitterMs','successPct','failures'):
                    if key in row:
                        public[key] = row[key]
                if group == 'outbounds':
                    public['history'] = [{k:h[k] for k in ('at','alive','latencyMs')} for h in row['history']]
                else:
                    public.update(family=row['family'], history=row['history'])
                report[group].append(public)
        return report

    def run(self, store, path, data):
        if path == '/api/client-history':
            return self.client_history(store, data)
        if path == '/api/health':
            require(not data, 'Health checks use saved settings only.')
            with store.lock:
                cfg = store.data.get('routing', {})
            store.health.run(cfg)
            return self.health_view(store)
        if not self.busy.acquire(blocking=False):
            raise Invalid('A routing check is already running.', 429)
        try:
            if path == '/api/warp':
                import warp
                require(not data,'WARP comparison takes no parameters.')
                now=time.monotonic()
                if now<self.warp_after:
                    raise Invalid('Wait five seconds between exit comparisons.',429)
                self.warp_after=now+5
                # IPs stay in the authenticated response only. No history or report.
                return warp.compare()
            if path == '/api/diagnose':
                return diagnose(store, data)
            require(set(data) in ({'tag'}, {'dns'}), 'Choose one saved outbound or resolver.')
            with store.lock:
                cfg = store.data.get('routing',{})
                self._sync(cfg)
                if 'tag' in data:
                    tag = data['tag']
                    require(isinstance(tag,str) and tag in self.exits, 'Apply this outbound first.')
                    row = self.exits[tag]
                    if tag=='warp' and cfg.get('warpSettings',{}).get('mode')=='tunnel':
                        import tunnel
                        sample=tunnel.status()
                        return dict(alive=sample['ready'],latencyMs=sample['latencyMs'],
                                    reason='Latest isolated gateway HTTPS check.' if sample['ready'] else 'Tunnel unavailable.')
                else:
                    servers = cfg.get('dns',[]) + [x['server'] for x in cfg.get('dnsRules',[])]
                    require(data['dns'] in servers, 'Apply this resolver first.')
            start = time.monotonic()
            try:
                if 'tag' in data:
                    _outbound_check(row, cfg.get('ipStrategy','UseIP'))
                    reason = 'HTTPS connectivity verified to a fixed test address.'
                else:
                    from health import _verify_answer
                    _verify_answer(_dns_check(data['dns']))
                    reason = 'Received a DNS answer for example.org.'
                alive = True
                latency = round(1000*(time.monotonic()-start), 1)
            except (OSError, ValueError, IndexError, struct.error, http.client.HTTPException, subprocess.SubprocessError):
                alive, latency = False, None
                reason = 'No valid reply. Check the route, service and firewall.'
            if 'tag' in data:
                with store.lock:
                    if cfg == store.data.get('routing',{}):
                        self._record(tag, int(time.time()), alive, latency, True)
            return dict(alive=alive, latencyMs=latency, reason=reason)
        finally:
            self.busy.release()
