"""Apply client changes and new listeners via Nodal's private Xray 26.11.9 API."""
import json
import re
import socket
import subprocess
import time


_CREDENTIAL = {'vless':'id', 'vmess':'id', 'trojan':'password',
               'shadowsocks':'password', 'hysteria':'auth'}
_DEPRECATION = re.compile(
    rb'\d{4}/\d\d/\d\d \d\d:\d\d:\d\d\.\d+ \[Warning\] common/errors: '
    rb'The feature .+ is deprecated, .+')


class ListenerUnavailable(Exception):
    """The new port failed its bind check before Xray received any RPC."""


def _index(users, field, credentials):
    # Only Nodal's opaque aliases may appear in rmu arguments.
    if not isinstance(users,list) or not users:
        raise ValueError
    result={}
    for user in users:
        email=user['email']
        key=user[field]
        if (not re.fullmatch(r'[0-9a-f]{24}@nodal\.local',email) or email in result
                or not isinstance(key,str) or not key or credentials.setdefault(key,email)!=email):
            raise ValueError
        result[email]=user
    return result


def _plan(previous, candidate):
    """Check the entire change before issuing the first non-transactional RPC."""
    old,new=previous.copy(),candidate.copy()
    before,after=old.pop('inbounds'),new.pop('inbounds')
    if old!=new:
        return None
    tags=[row['tag'] for row in after]
    if len(set(tags))!=len(tags) or any(not re.fullmatch('[0-9a-f]{24}',tag) for tag in tags):
        return None
    if len(after)==len(before)+1:
        # A waiting inbound can become active anywhere in the list. Existing
        # handlers must be identical, including their users and their order.
        existing={row['tag'] for row in before}
        if [row for row in after if row['tag'] in existing]!=before:
            return None
        listener,=[row for row in after if row['tag'] not in existing]
        stream=listener['streamSettings']
        if (listener['protocol']!='vless' or stream['network']!='tcp' or stream['security']!='tls'
                or not stream['tlsSettings']['certificates'] or listener['settings']['decryption']!='none'
                or any(row['port']==listener['port'] for row in before)):
            return None
        _index(listener['settings']['clients'],'id',{})
        return [],[],listener
    if len(before)!=len(after):
        return None
    additions=[]
    removals=[]
    credentials={}
    for left,right in zip(before,after):
        tag=right['tag']
        if left==right:
            continue
        protocol=right['protocol']
        if protocol not in _CREDENTIAL:
            return None
        a,b=left.copy(),right.copy()
        first,last=a['settings'].copy(),b['settings'].copy()
        a['settings'],b['settings']=first,last
        field=_CREDENTIAL[protocol]
        prior=_index(first.pop('clients'),field,credentials)
        desired=_index(last.pop('clients'),field,credentials)
        if a!=b or any(prior[k]!=desired[k] for k in prior.keys() & desired.keys()):
            return None
        added=[user for email,user in desired.items() if email not in prior]
        removed=[email for email in prior if email not in desired]
        if added:
            # adu builds an inbound to extract accounts. It needs a port but
            # no transport, certificate paths, or credentials of other users.
            additions.append(dict(tag=tag,protocol=protocol,port=right['port'],
                                  settings=dict(last,clients=added)))
        if removed:
            removals.append((tag,removed))
    return additions,removals,None


def _run(core, deadline, command, args, expected, payload=None):
    remaining=deadline-time.monotonic()
    if remaining<=0:
        return False
    result=subprocess.run([core.binary,'api',command,'--server='+core.addr,'-timeout','2',*args],
                          input=payload,capture_output=True,timeout=remaining)
    # The user commands can exit zero despite per-user RPC errors. Match
    # the exact acknowledgement, allowing only Xray's deprecation notices.
    return (result.returncode==0 and not result.stderr and
            [line for line in result.stdout.splitlines() if not _DEPRECATION.fullmatch(line)]
            == [line.encode() for line in expected])


def apply(core, config):
    """False requires immediate full reload, including after partial success."""
    try:
        if not core.addr.startswith('unix:///'):
            return False
        plan=_plan(core.applied,config)
        if not plan:
            return False
        additions,removals,listener=plan
        deadline=time.monotonic()+4
        if listener:
            # Preserve the running process on an occupied port. A race after
            # closing the probe still requires normal fallback if adi fails.
            try:
                with socket.socket() as probe:
                    probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                    probe.bind((listener['listen'],listener['port']))
                    probe.listen(1)
            except OSError as exc:
                raise ListenerUnavailable from exc
            payload=json.dumps(dict(inbounds=[listener]),allow_nan=False).encode()
            # adi prints the tag and an empty AddInboundResponse with a blank line.
            return _run(core,deadline,'adi',['stdin:'],['adding: '+listener['tag'],'{}',''],payload)
        if additions:
            expected=[]
            count=0
            for row in additions:
                expected.append('processing inbound: '+row['tag'])
                for user in row['settings']['clients']:
                    expected.extend(['add user: '+user['email'],'result: ok'])
                    count+=1
            expected.append(f'Added {count} user(s) in total.')
            payload=json.dumps(dict(inbounds=additions),allow_nan=False).encode()
            if not _run(core,deadline,'adu',['stdin:'],expected,payload):
                return False
        for tag,emails in removals:
            expected=['remove user: '+email for email in emails]
            expected.append(f'Removed {len(emails)} user(s) in total.')
            if not _run(core,deadline,'rmu',['-tag='+tag,*emails],expected):
                return False
        return bool(additions or removals)
    except (KeyError,TypeError,ValueError,AttributeError,OSError,subprocess.SubprocessError):
        return False
