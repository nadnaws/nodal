"""Bounded settings snapshots committed atomically with state.json."""
import copy
import json
import re
from engine import CLIENT_FIELDS, INBOUND_FIELDS, find, initial, integer, now_ms, preferences, require

SCOPES = {'prefs':'Panel preferences', 'routing':'Routing policy',
          'inbound':'Inbound settings', 'client':'Client settings'}
ACTIONS = set(SCOPES) | {'new-inbound','import-inbound','clone-inbound','delete-inbound',
    'new-client','bulk-clients','copy-clients','delete-client','rotate','pause','resume',
    'restart','reset-inbounds','reset-clients','delete-depleted','quick-create','rollback'}
LIMIT = 30
BUDGET = 1024 * 1024


def size(value):
    return len(json.dumps(value, separators=(',', ':')))


def validate(state):
    entries = state.get('changes', [])
    require(isinstance(entries,list) and len(entries)<=LIMIT and size(entries)<=BUDGET,
            'Invalid change history.')
    last = 0
    for event in entries:
        require(isinstance(event,dict) and event.keys() <=
                {'revision','at','action','scope','id','client','before'})
        last = integer(event.get('revision'), last+1, state['revision'])
        integer(event.get('at'))
        action = event.get('action')
        require(isinstance(action,str) and action in ACTIONS)
        scope = event.get('scope')
        if scope is None:
            require(set(event) == {'revision','at','action'})
            continue
        require(isinstance(scope,str) and scope in SCOPES and action in (scope,'rollback'))
        for key, needed in [('id',scope in ('inbound','client')),('client',scope=='client')]:
            require((key in event) == needed)
            if needed:
                require(isinstance(event[key],str) and re.fullmatch('[0-9a-f]{24}',event[key]))
        before = event.get('before')
        require(isinstance(before,dict))
        if scope=='routing':
            # References may have been deleted. Revalidate against live records on restore.
            require(before.keys() <= {'dns','dnsRules','dnsCache','dnsFallback','hosts','ipStrategy',
                    'outbounds','rules','balancers','probeInterval','split','autoBenchmark'})
        elif scope=='prefs':
            require(before.keys() <= initial()['prefs'].keys())
            preferences(before)
        else:
            fields = CLIENT_FIELDS if scope=='client' else INBOUND_FIELDS - {'clients'}
            row = find(state['items'],event['id'])
            if scope=='client':
                find(row['clients'],event['client'])
            require(before.keys() <= fields and before.get('id') == event.get('client',event['id']))


def snapshot(store, state, scope, body):
    if scope not in SCOPES:
        return {}
    if scope in ('routing','prefs'):
        return dict(scope=scope, before=state.get(scope,{}))
    row = find(state['items'],body.get('id'))
    if scope=='client':
        user = find(row['clients'],body.get('client'))
        return dict(scope=scope,id=row['id'],client=user['id'],before=store._client_template(user))
    before = store._template(row,False)
    del before['clients']
    before.setdefault('sessionResumption',False)
    return dict(scope=scope,id=row['id'],before=before)


def restore(store, state, target):
    integer(target,1)
    event = next((r for r in state.get('changes',[]) if r['revision']==target),None)
    require(event and 'scope' in event,'This change has no restorable settings.')
    scope, before = event['scope'], copy.deepcopy(event['before'])
    if scope=='routing':
        state['routing'] = before
    elif scope=='prefs':
        state['prefs'] = preferences(before)
    else:
        before['id'] = event['id']
        if scope=='client':
            before['client'] = event['client']
        store.edit(state['items'],before,scope)
    return scope,event


def record(store, candidate, action, scope, body):
    event = dict(revision=candidate['revision'],at=now_ms()//1000,action=action)
    settings = snapshot(store,store.data,scope,body)
    if size(settings) < BUDGET-256:
        event.update(copy.deepcopy(settings))
    entries = candidate.setdefault('changes',[])
    entries.append(event)
    del entries[:-LIMIT]
    if action in ('delete-depleted','delete-client','delete-inbound'):
        live = {r['id']:{u['id'] for u in r['clients']} for r in candidate['items']}
        for old in entries:
            if 'id' in old and (old['id'] not in live or
                    ('client' in old and old['client'] not in live[old['id']])):
                for key in ('scope','before','id','client'):
                    old.pop(key,None)
    while size(entries)>BUDGET:
        entries.pop(0)


def view(store):
    with store.lock:
        changes = []
        for event in reversed(store.data.get('changes',[])):
            scope = event.get('scope')
            action = event['action']
            summary = SCOPES.get(scope,action.replace('-',' ').capitalize())
            if action=='rollback' and scope:
                summary = 'Restored ' + summary.lower()
            detail = 'Activity only. No settings snapshot available.'
            if scope:
                current = snapshot(store,store.data,scope,event)['before']
                before = event['before']
                fields = sorted(k for k in before.keys()|current.keys() if current.get(k)!=before.get(k))
                detail = ('Restores ' + ', '.join(fields) if fields else 'Already matches current settings.')
                if scope in ('inbound','client'):
                    detail = current['name']+' · '+detail
            changes.append(dict(revision=event['revision'],at=event['at'],action=action,
                                summary=summary,detail=detail,canRollback=bool(scope)))
        return dict(revision=store.data['revision'],changes=changes)
