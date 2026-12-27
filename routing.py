"""Translate Nodal's constrained network settings into native core objects."""
import copy
import ipaddress
import re

from access import domain_name
from engine import require, integer, Invalid

TAG = re.compile(r'[a-zA-Z0-9_-]{1,48}')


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
        if public and (not ip.is_global or ip.is_multicast):
            raise ValueError()
    except ValueError:
        raise Invalid('Use public IPs for resolvers and proxy servers, and valid addresses or CIDRs for rules.') from None


def check_domain(value, match=False):
    require(type(value) is str, 'Enter a DNS name.')
    if match:
        value=value.removeprefix('domain:').removeprefix('full:')
    try:
        require(value==domain_name(value),'Use lowercase DNS names.')
    except ValueError:
        raise Invalid('Enter a valid domain with an optional domain: or full: prefix in rules.') from None


def new_tag(item, tags):
    tag=item.get('tag')
    require(isinstance(tag,str) and TAG.fullmatch(tag) and tag not in tags, 'Use a unique 1–48 character tag.')
    tags.add(tag)
    return tag


def configure(result,state):
    cfg=state.get('routing',{})
    keys(cfg,'dns hosts outbounds rules balancers')
    dns=array(cfg.get('dns',[]),16)
    for server in dns:
        address(server,public=True)
    hosts=cfg.get('hosts',{})
    require(type(hosts) is dict and len(hosts)<=256, 'Expected a DNS hosts object with up to 256 entries.')
    for name,ip in hosts.items():
        check_domain(name)
        address(ip)
    if dns or hosts:
        result['dns']=dict(servers=dns or ['localhost'],hosts=hosts)
    tags={'internet','deny','metrics'}
    for item in array(cfg.get('outbounds',[]),32):
        keys(item,'protocol tag strategy address port')
        tag=new_tag(item,tags)
        protocol=item.get('protocol')
        if protocol=='freedom':
            keys(item,'tag protocol strategy')
            strategy=item.get('strategy','UseIP')
            require(strategy in ('AsIs','UseIP','UseIPv4','UseIPv6'),'Invalid outbound address strategy.')
            outbound=copy.deepcopy(result['outbounds'][0])
            outbound['tag']=tag
            outbound['settings']['domainStrategy']=strategy
        elif protocol=='blackhole':
            keys(item,'tag protocol')
            outbound=dict(tag=tag,protocol=protocol)
        else:
            require(protocol in ('http','socks'),'Unsupported outbound protocol.')
            keys(item,'tag protocol address port')
            address(item.get('address'),public=True)
            outbound=dict(tag=tag,protocol=protocol,settings=dict(servers=[
                dict(address=item['address'],port=integer(item.get('port'),1,65535))]))
        result['outbounds'].append(outbound)
    routes=result['routing']
    destinations=tags-{'metrics'}
    pools=set()
    for pool in array(cfg.get('balancers',[]),16):
        keys(pool,'tag selector strategy')
        tag=new_tag(pool,tags)
        pools.add(tag)
        selectors=array(pool.get('selector'),32,1)
        # Core selectors are prefixes, so reject unexpected extra matches.
        require(all(isinstance(s,str) and s in destinations for s in selectors)
            and all(t in selectors or not t.startswith(tuple(selectors)) for t in destinations),
            'Select valid outbound tags without ambiguous prefixes.')
        method=pool.get('strategy','random')
        require(method in ('random','roundRobin'),'Select random or roundRobin balancing.')
        routes.setdefault('balancers',[]).append(dict(tag=tag,selector=selectors,strategy=dict(type=method)))
    inbound_ids={row['id'] for row in state['items']}
    for rule in array(cfg.get('rules',[]),256):
        keys(rule,'ip domain inboundTag port network protocol outboundTag balancerTag')
        dest=rule.get('outboundTag',rule.get('balancerTag'))
        require(len(rule)>1 and isinstance(dest,str) and
                (('outboundTag' in rule) != ('balancerTag' in rule)) and
                dest in (destinations if 'outboundTag' in rule else pools),
                'A rule needs a match and exactly one valid destination.')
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
        routes['rules'].append(dict(type='field',**rule))


def redacted(obj):
    if isinstance(obj,list):
        return [redacted(x) for x in obj]
    if isinstance(obj,dict):
        return {k:'[redacted]' if k.lower() in ('id','password','secret','privatekey','token','pass','auth','key','user')
                else redacted(v) for k,v in obj.items()}
    return obj
