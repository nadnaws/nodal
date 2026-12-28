"""Apply client membership changes to Nodal's private Xray 26.11.9 API."""
import json
import re
import subprocess
import time


_CREDENTIAL = {'vless':'id', 'vmess':'id', 'trojan':'password',
               'shadowsocks':'password', 'hysteria':'auth'}
_DEPRECATION = re.compile(
    rb'\d{4}/\d\d/\d\d \d\d:\d\d:\d\d\.\d+ \[Warning\] common/errors: '
    rb'The feature .+ is deprecated, .+')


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
    if old!=new or len(before)!=len(after):
        return None
    additions=[]
    removals=[]
    tags=set()
    credentials={}
    for left,right in zip(before,after):
        tag=right['tag']
        if not re.fullmatch('[0-9a-f]{24}',tag) or tag in tags:
            return None
        tags.add(tag)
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
    return additions,removals


def _run(core, deadline, command, args, expected, payload=None):
    remaining=deadline-time.monotonic()
    if remaining<=0:
        return False
    result=subprocess.run([core.binary,'api',command,'--server='+core.addr,'-timeout','2',*args],
                          input=payload,capture_output=True,timeout=remaining)
    # Both tools can exit zero despite per-user RPC errors. Match each alias
    # and the exact success total, allowing only Xray's deprecation notices.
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
        additions,removals=plan
        deadline=time.monotonic()+4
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
