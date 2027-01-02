"""Translate Nodal's constrained network settings into native core objects."""
import copy
import ipaddress
import re

from access import domain_name
from engine import MAX_CLIENTS, Invalid, boolean, client_email, integer, require

HTTPS_DNS = ('https://1.1.1.1/dns-query','https://8.8.8.8/dns-query','https://9.9.9.9/dns-query')
IP_STRATEGIES = ('UseIP','UseIPv4v6','UseIPv6v4','ForceIPv4','ForceIPv6','ForceIP')
PROBE_URL = 'https://www.google.com/generate_204'
STICKY_COOLDOWN = 120
STICKY_MARGIN_MS = 25
WARP_MAX_STREAMS = 1000
TAG = re.compile(r'[a-zA-Z0-9_-]{1,48}')
ROUTING_FIELDS = ('dns dnsRules dnsCache dnsFallback adaptiveDns hosts ipStrategy outbounds '
                  'rules balancers probeInterval split autoBenchmark warpSettings')


def keys(obj, allowed):
    require(type(obj) is dict and set(obj)<=set(allowed.split()), 'Unexpected network setting.')


def array(values, cap=128, minimum=0):
    require(type(values) is list and minimum<=len(values)<=cap, f'Expected a list with {minimum}–{cap} entries.')
    return values


def address(value, public=False, network=False):
    try:
        if not isinstance(value,str) or '%' in value:
            raise ValueError()
        ip=(ipaddress.ip_network if network else ipaddress.ip_address)(value)
        if public and isinstance(ip,ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip=ip.ipv4_mapped
        if public and (not ip.is_global or ip.is_multicast):
            raise ValueError()
    except ValueError:
        raise Invalid('Use public IPs for resolvers and proxy servers, and valid addresses or CIDRs for rules.') from None


def check_domain(value, match=False):
    require(type(value) is str, 'Enter a DNS name.')
    if match and value.startswith(('domain:','full:')):
        value=value.split(':',1)[1]
    try:
        require(value==domain_name(value),'Use lowercase DNS names.')
    except ValueError:
        raise Invalid('Enter a valid domain with an optional domain: or full: prefix in rules.') from None


def new_tag(item, tags):
    tag=item.get('tag')
    require(isinstance(tag,str) and TAG.fullmatch(tag) and tag not in tags, 'Use a unique 1–48 character tag.')
    tags.add(tag)
    return tag


def configure_dns(result,cfg,private):
    def resolver(server):
        if server not in HTTPS_DNS:
            require(not private, 'Privacy requires encrypted DNS for every resolver and DNS rule.')
            address(server,public=True)
        return server

    defaults=array(cfg.get('dns',[]),16)
    require(not private or defaults,'Privacy requires at least one encrypted DNS resolver.')
    cache=boolean(cfg.get('dnsCache',True))
    fallback=boolean(cfg.get('dnsFallback',True))
    # Health suggestions only become runtime settings via a reviewed DNS reorder.
    boolean(cfg.get('adaptiveDns',False))
    defaults=[resolver(server) for server in defaults]
    servers=[]
    rules=array(cfg.get('dnsRules',[]),32)
    for item in rules:
        keys(item,'domains server')
        domains=array(item.get('domains'),256,1)
        for domain in domains:
            require(isinstance(domain,str) and domain.startswith(('domain:','full:')),
                    'Start DNS rules with domain: or full:.')
            check_domain(domain,True)
        servers.append(dict(address=resolver(item.get('server')),domains=domains,
                            skipFallback=True,finalQuery=not fallback))
    # With disableFallback Xray logs every unmatched name at warning level
    # and falls back to server zero. Stop after the first eligible query instead.
    if fallback:
        servers.extend(defaults or ['localhost'])
    else:
        servers.append(dict(address=defaults[0] if defaults else 'localhost',finalQuery=True))
    hosts=cfg.get('hosts',{})
    require(type(hosts) is dict and len(hosts)<=256, 'Expected a DNS hosts object with up to 256 entries.')
    for name,ip in hosts.items():
        check_domain(name)
        address(ip)
    if defaults or hosts or rules or not cache or not fallback:
        result['dns']=dict(servers=servers,hosts=hosts,disableCache=not cache)
    return fallback


def configure_outbounds(result,cfg):
    strategy=cfg.get('ipStrategy','UseIP')
    require(strategy in IP_STRATEGIES,'Invalid IP preference.')
    items=array(cfg.get('outbounds',[]),32)
    for item in items:
        keys(item,'protocol tag strategy address port')
    private=strategy=='ForceIP' or any(item.get('strategy')=='ForceIP' for item in items)
    fallback=configure_dns(result,cfg,private)

    def effective(value):
        # A forced global policy cannot be weakened by a saved per-exit choice.
        if strategy.startswith('Force') or value=='AsIs':
            value=strategy
        # UseIP variants retry through the system on lookup failure. ForceIP
        # variants preserve the same family order without bypassing Xray DNS.
        return value if fallback else value.replace('Use','Force',1)

    direct=result['outbounds'][0]
    direct['streamSettings']['sockopt']['domainStrategy']=effective(strategy)
    tags={'internet','deny','metrics'}
    for item in items:
        tag=new_tag(item,tags)
        protocol=item.get('protocol')
        if protocol=='freedom':
            keys(item,'tag protocol strategy')
            choice=item.get('strategy',strategy)
            require(choice in IP_STRATEGIES+('AsIs','UseIPv4','UseIPv6'),'Invalid outbound address strategy.')
            outbound=copy.deepcopy(direct)
            outbound['tag']=tag
            outbound['streamSettings']['sockopt']['domainStrategy']=effective(choice)
        elif protocol=='warp':
            # The one loopback exception cannot be repointed by an imported
            # draft, a user-defined proxy or an untrusted backup.
            import warp
            keys(item,'tag protocol')
            require(tag=='warp','Use the fixed tag warp for Cloudflare WARP.')
            options=cfg.get('warpSettings',{})
            if isinstance(options,dict) and options.get('mode')=='tunnel':
                # Only the private runtime may hydrate the local WireGuard keys.
                result['outbounds'].append(dict(tag=tag,protocol='blackhole'))
                continue
            outbound=dict(tag=tag,protocol='socks',settings=dict(servers=[
                dict(address=warp.HOST,port=warp.PORT)]))
            if strategy!='UseIP' or not fallback:
                outbound['targetStrategy']=effective(strategy)
        elif protocol=='blackhole':
            keys(item,'tag protocol')
            outbound=dict(tag=tag,protocol=protocol)
        else:
            require(protocol in ('http','socks'),'Unsupported outbound protocol.')
            keys(item,'tag protocol address port')
            address(item.get('address'),public=True)
            outbound=dict(tag=tag,protocol=protocol,settings=dict(servers=[
                dict(address=item['address'],port=integer(item.get('port'),1,65535))]))
            if strategy!='UseIP' or not fallback:
                outbound['targetStrategy']=effective(strategy)
        result['outbounds'].append(outbound)
    return tags-{'metrics'}


def configure_balancers(result,cfg,destinations):
    routes=result['routing']
    tags=destinations|{'metrics'}
    pools=set()
    observed=[]
    interval=integer(cfg.get('probeInterval',60),10,3600)
    boolean(cfg.get('autoBenchmark',False))
    for pool in array(cfg.get('balancers',[]),16):
        keys(pool,'tag selector strategy fallbackTag cooldown marginMs')
        tag=new_tag(pool,tags)
        pools.add(tag)
        selectors=array(pool.get('selector'),32,1)
        # Core selectors are prefixes, so reject unexpected extra matches.
        require(all(isinstance(s,str) and s in destinations for s in selectors)
            and all(t in selectors or not t.startswith(tuple(selectors)) for t in destinations),
            'Select valid outbound tags without ambiguous prefixes.')
        method=pool.get('strategy','random')
        require(method in ('random','roundRobin','leastPing','sticky'),'Invalid balancing strategy.')
        if method=='sticky':
            integer(pool.get('cooldown',STICKY_COOLDOWN),0,3600)
            integer(pool.get('marginMs',STICKY_MARGIN_MS),0,1000)
            # The empty settings also distinguish sticky from ordinary leastPing
            # on apply, so switching modes always drops any live override.
            strategy=dict(type='leastPing',settings={})
            if 'RoutingService' not in result['api']['services']:
                result['api']['services'].append('RoutingService')
        else:
            require('cooldown' not in pool and 'marginMs' not in pool,
                    'Cooldown and margin apply only to sticky groups.')
            strategy=dict(type=method)
        compiled=dict(tag=tag,selector=selectors,strategy=strategy)
        if 'fallbackTag' in pool:
            fallback=pool['fallbackTag']
            require(isinstance(fallback,str) and fallback in destinations and fallback not in selectors,
                    'Choose a fallback outbound outside the selected group.')
            compiled['fallbackTag']=fallback
        elif method in ('leastPing','sticky'):
            # Without a fallback Xray can use the default direct outbound
            # before the first successful probe or when the whole pool fails.
            compiled['fallbackTag']='deny'
        if 'fallbackTag' in compiled:
            observed.extend(selectors)
        routes.setdefault('balancers',[]).append(compiled)
    if observed:
        result['observatory']=dict(subjectSelector=list(dict.fromkeys(observed)),probeURL=PROBE_URL,
                                   probeInterval=f'{interval}s',enableConcurrency=True)
        result['api']['services'].append('ObservatoryService')
    return pools


def configure(result,state):
    cfg=state.get('routing',{})
    keys(cfg,ROUTING_FIELDS)
    destinations=configure_outbounds(result,cfg)
    pools=configure_balancers(result,cfg,destinations)
    tcp_only=set()
    if any(row['protocol']=='warp' for row in cfg.get('outbounds',[])):
        tcp_only.add('warp')
        related = [pool for pool in cfg.get('balancers',[])
                   if 'warp' in pool['selector'] or pool.get('fallbackTag')=='warp']
        tcp_only.update(pool['tag'] for pool in related)
        settings = cfg.get('warpSettings', {})
        keys(settings,'limit burstLimit recovery privacy mode')
        mode=settings.get('mode','proxy')
        require(mode in ('proxy','tunnel'),'Choose Local proxy or Tunnel mode.')
        # Preserve explicitly configured failover on upgrades. New rules can
        # opt into privacy only if every possible WARP pool exit is private.
        safe = all(p['selector']==['warp'] and p.get('fallbackTag','deny')=='deny' for p in related)
        private = boolean(settings.get('privacy',safe))
        require(not private or safe,'Privacy mode requires WARP-only balancers with no direct fallback.')
        if private:
            for pool in result['routing'].get('balancers',[]):
                if pool['tag'] in tcp_only:
                    pool['fallbackTag']='deny'
        limit = integer(settings.get('limit',32),4,128)
        # Migrate the 0.8.5 stock setting. Preserve nonstandard fixed caps.
        burst = integer(settings.get('burstLimit',48 if limit==32 else limit),limit,WARP_MAX_STREAMS)
        recovery=boolean(settings.get('recovery',True))
        if mode=='tunnel':
            require(private,'Tunnel mode requires privacy and no Direct fallback.')
            tcp_only.clear()
            result['_nodalTunnel']=True
        else:
            result['_nodalWarp']=dict(limit=limit,burstLimit=burst,recovery=recovery,privacy=private)
    else:
        require('warpSettings' not in cfg,'Add the WARP outbound before configuring protection.')
    rules=array(cfg.get('rules',[]),256)
    if not rules:
        return
    inbound_ids={row['id'] for row in state['items']}
    clients={user['id']:user for row in state['items'] for user in row['clients']}
    for saved in rules:
        keys(saved,'ip domain inboundTag clients port network protocol outboundTag balancerTag enabled')
        rule=saved.copy()
        enabled=boolean(rule.pop('enabled',True))
        dest=rule.get('outboundTag',rule.get('balancerTag'))
        require(len(rule)>1 and isinstance(dest,str) and
                (('outboundTag' in rule) != ('balancerTag' in rule)) and
                dest in (destinations if 'outboundTag' in rule else pools),
                'A rule needs a match and exactly one valid destination.')
        if dest in tcp_only:
            require(rule.get('network')=='tcp','Choose TCP for WARP rules and groups that include WARP.')
        if 'domain' in rule:
            for name in array(rule['domain'],256,1):
                if not (isinstance(name,str) and re.fullmatch(r'geosite:[a-zA-Z0-9_@.-]{1,96}',name)):
                    check_domain(name,True)
        if 'ip' in rule:
            for ip in array(rule['ip'],256,1):
                if not (isinstance(ip,str) and re.fullmatch(r'geoip:[a-zA-Z0-9_-]{1,64}',ip)):
                    address(ip,network=True)
        if 'inboundTag' in rule:
            require(all(isinstance(i,str) and i in inbound_ids for i in array(rule['inboundTag'],128,1)),
                    'A routing rule refers to a missing inbound. Update the rule first.')
        if 'clients' in rule:
            ids=array(rule.pop('clients'),MAX_CLIENTS,1)
            require(all(isinstance(uid,str) and uid in clients for uid in ids),
                    'A routing rule refers to a missing client. Update the rule first.')
            rule['user']=[client_email(clients[uid]) for uid in ids]
        if 'port' in rule:
            value=rule['port']
            require(type(value) is str and len(value)<512,'Use port numbers or ranges separated by commas.')
            for section in value.split(','):
                require(re.fullmatch(r'[0-9]{1,5}(?:-[0-9]{1,5})?',section),'Invalid port range.')
                ends=section.split('-')
                require(1<=int(ends[0])<=int(ends[-1])<=65535,'Invalid port range.')
        if 'network' in rule:
            require(rule['network'] in ('tcp','udp','tcp,udp'),'Check the rule network.')
        if 'protocol' in rule:
            require(all(p in ('http','tls','quic','bittorrent') for p in array(rule['protocol'],4,1)),
                    'Unsupported traffic protocol.')
        if enabled:
            result['routing']['rules'].append(dict(type='field',**rule))


def redacted(obj):
    if isinstance(obj,list):
        return [redacted(x) for x in obj]
    if isinstance(obj,dict):
        if obj.get('_nodalTunnel') is True and 'outbounds' in obj:
            obj=dict(obj,outbounds=[
                dict(tag='warp',protocol='wireguard',settings='[redacted]')
                if row.get('tag')=='warp' else row for row in obj['outbounds']])
        return {k:'[redacted]' if k.lower() in ('id','password','secret','privatekey','secretkey','presharedkey','token','pass','auth','key','user')
                else redacted(v) for k,v in obj.items() if k not in ('_nodalWarp','_nodalTunnel')}
    return obj
