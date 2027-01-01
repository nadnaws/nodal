"""Routing policies, including validation of inactive settings and old backups."""
import copy
import json
import tempfile
import unittest
from unittest.mock import patch

from test_engine import Fake, Invalid, Store, initial, sample
from engine import Core, RESERVED, client_email
from routing import HTTPS_DNS, IP_STRATEGIES, PROBE_URL, redacted


def compile_policy(**cfg):
    return Store.validate_state(dict(initial(),routing=cfg))


def strategy(outbound):
    return outbound['streamSettings']['sockopt']['domainStrategy']


class ResolverPolicies(unittest.TestCase):
    def test_adaptive_dns_is_only_a_preference(self):
        policy=dict(dns=list(HTTPS_DNS),ipStrategy='ForceIP',dnsFallback=False,
                    dnsRules=[dict(server=HTTPS_DNS[2],domains=['domain:example.org'])])
        for enabled in (True,False):
            self.assertEqual(compile_policy(**policy,adaptiveDns=enabled),compile_policy(**policy))
            self.assertEqual(compile_policy(adaptiveDns=enabled),compile_policy())
        for invalid in (0,1,'true',None,[],{}):
            with self.subTest(value=invalid),self.assertRaises(Invalid):
                compile_policy(adaptiveDns=invalid)
        with self.assertRaises(Invalid):
            compile_policy(adaptiveDns=True,ipStrategy='ForceIP',dns=['1.1.1.1'])

    def test_adaptive_dns_no_restart_and_legacy_rollback(self):
        with tempfile.TemporaryDirectory() as folder:
            core=Fake()
            store=Store(folder,core)
            legacy=dict(dns=['1.1.1.1','9.9.9.9'])
            enabled=dict(legacy,adaptiveDns=True)
            store.change(dict(action='routing',confirmed=True,revision=1,routing=legacy))
            # Exercise the real Core equality guard. No core check or launch is needed.
            with patch.object(core,'apply',Core.apply.__get__(core)),patch('engine.subprocess.run') as run:
                edit=store.change(dict(action='routing',confirmed=True,revision=2,routing=enabled))
                run.assert_not_called()
            restored=store.change(dict(action='rollback',confirmed=True,revision=3,target=edit['revision']))
            self.assertEqual(store.data['routing'],legacy)
            store=Store(folder,Fake())
            self.assertNotIn('adaptiveDns',store.routes.health_view(store))
            store.change(dict(action='rollback',confirmed=True,revision=4,target=restored['revision']))
            self.assertEqual(store.data['routing'],enabled)
            self.assertEqual(store.routes.health_view(store)['adaptiveDns']['current'],legacy['dns'])
            self.assertNotIn('adaptiveDns',store.routes.report(store))
            state=copy.deepcopy(store.data)
            state['changes'][-1]['before']['adaptiveDns']='false'
            with self.assertRaises(Invalid):
                Store.validate_state(state)

    def test_automatic_checks_only_propose_until_confirmed(self):
        with tempfile.TemporaryDirectory() as folder:
            store=Store(folder,Fake())
            policy=dict(adaptiveDns=True,autoBenchmark=True,dns=list(HTTPS_DNS[:2]),
                        ipStrategy='ForceIP',dnsRules=[dict(server=HTTPS_DNS[2],domains=['full:a.test'])])
            store.change(dict(action='routing',confirmed=True,revision=1,routing=policy))
            saved=store.path.read_bytes()
            original=copy.deepcopy(store.core.applied)
            timings=dict(zip(HTTPS_DNS,[90,25,1]))
            def measure(kind,server):
                return (timings.get(server),None,None)
            try:
                with patch('health._measure',measure),patch('health.time.monotonic') as clock:
                    for now in (100,400,700):
                        clock.return_value=now
                        store.health.tick(policy)
                    suggestion=store.routes.health_view(store)['adaptiveDns']
            finally:
                store.health._pool.shutdown()
            self.assertEqual(suggestion['order'],list(reversed(HTTPS_DNS[:2])))
            self.assertEqual(store.path.read_bytes(),saved)
            self.assertEqual(store.core.applied,original)
            draft=dict(policy,dns=suggestion['order'])
            store.change(dict(action='routing',confirmed=True,revision=2,routing=draft))
            servers=store.core.applied['dns']['servers']
            self.assertEqual(servers[0],original['dns']['servers'][0])
            self.assertEqual(servers[1:],suggestion['order'])

    def test_default_and_legacy(self):
        cfg=compile_policy()
        self.assertNotIn('dns',cfg)
        self.assertNotIn('observatory',cfg)
        self.assertEqual(strategy(cfg['outbounds'][0]),'UseIP')
        self.assertEqual(compile_policy(hosts={'example.org':'127.0.0.1'})['dns']['servers'],['localhost'])
        exits=compile_policy(outbounds=[dict(tag='alt',protocol='freedom',strategy='UseIPv4'),
                                        dict(tag='plain',protocol='freedom',strategy='AsIs')])['outbounds']
        self.assertEqual([strategy(exits[i]) for i in (0,2,3)],['UseIP','UseIPv4','UseIP'])
        self.assertEqual(exits[2]['settings']['finalRules'],[dict(action='block',ip=RESERVED)])

    def test_rules_cache_and_fallback(self):
        rules=[dict(domains=['domain:example.org','full:foo.example.net'],server=HTTPS_DNS[0]),
               dict(domains=['domain:example.net'],server='9.9.9.9')]
        defaults=['1.1.1.1','2606:4700:4700::1111']
        for fallback in (True,False):
            cfg=compile_policy(dns=defaults,dnsRules=rules,dnsCache=False,dnsFallback=fallback,
                               ipStrategy='UseIPv4v6')
            self.assertTrue(cfg['dns']['disableCache'])
            servers=cfg['dns']['servers']
            self.assertEqual(servers[:2],[dict(address=r['server'],domains=r['domains'],
                                                skipFallback=True,finalQuery=not fallback) for r in rules])
            self.assertEqual(servers[2:],defaults if fallback else [dict(address=defaults[0],finalQuery=True)])
            self.assertEqual(strategy(cfg['outbounds'][0]),'UseIPv4v6' if fallback else 'ForceIPv4v6')
        self.assertFalse(compile_policy(dns=defaults)['dns']['disableCache'])

    def test_forced_resolution_on_all_exits(self):
        for mode in IP_STRATEGIES:
            with self.subTest(mode=mode):
                exits=compile_policy(dns=list(HTTPS_DNS),ipStrategy=mode,outbounds=[
                    dict(tag='alt',protocol='freedom',strategy='UseIPv6'),
                    dict(tag='web',protocol='http',address='8.8.8.8',port=8080),
                    dict(tag='other',protocol='socks',address='9.9.9.9',port=1080)])['outbounds']
                self.assertEqual(strategy(exits[0]),mode)
                self.assertEqual(strategy(exits[2]),mode if mode.startswith('Force') else 'UseIPv6')
                for outbound in exits[3:]:
                    self.assertEqual(outbound.get('targetStrategy'),None if mode=='UseIP' else mode)

    def test_privacy_cannot_fall_back_to_cleartext(self):
        for cfg in ({},dict(dns=['1.1.1.1']),dict(dns=[HTTPS_DNS[1],'8.8.8.8']),
                    dict(dns=[HTTPS_DNS[0]],dnsRules=[dict(domains=['full:site.test'],server='8.8.4.4')])):
            with self.subTest(cfg=cfg),self.assertRaises(Invalid):
                compile_policy(ipStrategy='ForceIP',**cfg)
        with self.assertRaises(Invalid):
            compile_policy(outbounds=[dict(tag='alt',protocol='freedom',strategy='ForceIP')])
        cfg=compile_policy(ipStrategy='ForceIP',dns=list(HTTPS_DNS),dnsFallback=True,
                           dnsRules=[dict(domains=['domain:example.org'],server=HTTPS_DNS[2])])
        self.assertNotIn('localhost',json.dumps(cfg['dns']))
        self.assertEqual(strategy(cfg['outbounds'][0]),'ForceIP')

    def test_invalid_resolvers_and_rules(self):
        for bad in (None,{},[],1,'127.0.0.1','::1','::ffff:127.0.0.1','::ffff:224.0.0.1','fe80::1%eth0',
                    'https://1.1.1.1/dns-query?x','https://example.org/dns-query','https://1.1.1.1@localhost/dns-query',
                    'https+local://8.8.8.8/dns-query','http://1.1.1.1/dns-query','8.8.8.8:53'):
            with self.subTest(server=bad),self.assertRaises(Invalid):
                compile_policy(dns=[bad])
            with self.subTest(scoped=bad),self.assertRaises(Invalid):
                compile_policy(dnsRules=[dict(domains=['domain:example.org'],server=bad)])
        for domains in ([],['example.org'],['domain:full:foo.org'],['domain:bad'],['regexp:.*'],
                        ['domain:example.org']*257,[{}]):
            with self.subTest(domains=domains),self.assertRaises(Invalid):
                compile_policy(dnsRules=[dict(domains=domains,server=HTTPS_DNS[0])])
        rule=dict(domains=['full:example.org'],server='1.1.1.1')
        for cfg in (dict(ipStrategy='AsIs'),dict(dnsCache=0),dict(dnsFallback=None),dict(dnsRules=[rule]*33),
                    dict(dnsRules=[dict(rule,skipFallback=True)]),dict(dns=['1.1.1.1']*17)):
            with self.subTest(cfg=cfg),self.assertRaises(Invalid):
                compile_policy(**cfg)


class GroupPolicies(unittest.TestCase):
    def test_observation_opt_in_and_fail_closed(self):
        alt=dict(tag='alt',protocol='freedom')
        pool=dict(tag='primary',selector=['internet','alt'])
        for method in ('random','roundRobin'):
            cfg=compile_policy(outbounds=[alt],balancers=[dict(pool,strategy=method)])
            self.assertNotIn('observatory',cfg)
            self.assertNotIn('ObservatoryService',cfg['api']['services'])
        cfg=compile_policy(outbounds=[alt],balancers=[dict(pool,strategy='leastPing')])
        self.assertEqual(cfg['routing']['balancers'][0]['fallbackTag'],'deny')
        self.assertEqual(cfg['observatory']['probeInterval'],'60s')
        pools=[dict(pool,tag=method,strategy=method,fallbackTag='deny')
               for method in ('random','roundRobin','leastPing')]
        for interval in (10,3600):
            cfg=compile_policy(outbounds=[alt],balancers=pools,probeInterval=interval)
            self.assertEqual(cfg['observatory'],dict(subjectSelector=['internet','alt'],probeURL=PROBE_URL,
                                                     probeInterval=f'{interval}s',enableConcurrency=True))
            self.assertEqual(cfg['api']['services'].count('ObservatoryService'),1)
            self.assertEqual([b['fallbackTag'] for b in cfg['routing']['balancers']],['deny']*3)

    def test_invalid_groups(self):
        pool=dict(tag='p',selector=['internet'])
        for bad in (dict(strategy='unknown'),dict(fallbackTag='internet'),dict(fallbackTag='metrics'),
                    dict(fallbackTag='p'),dict(fallbackTag=''),dict(fallbackTag=[]),dict(fallbackTag=None),
                    dict(selector=['missing']),dict(selector=['metrics']),dict(selector=[]),
                    dict(probeURL='https://example.org')):
            with self.subTest(bad=bad),self.assertRaises(Invalid):
                compile_policy(balancers=[dict(pool,**bad)])
        for interval in (True,None,9,3601,'10',10.5):
            with self.subTest(interval=interval),self.assertRaises(Invalid):
                compile_policy(probeInterval=interval)
        with self.assertRaises(Invalid):
            compile_policy(outbounds=[dict(tag='internet2',protocol='freedom')],balancers=[pool])
        with self.assertRaises(Invalid):
            compile_policy(probeURL='http://127.0.0.1')


class ClientPolicies(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store=Store(folder.name,Fake(),'example.org')
        self.rid=sample(self.store)
        self.change('new-client',name='Alice',enabled=True,limit=0,expiry=0)
        self.user=self.store.data['items'][0]['clients'][0]
        self.uid=self.user['id']

    def change(self,action,**kwargs):
        return self.store.change(dict(action=action,confirmed=True,id=self.rid,
                                      revision=self.store.data['revision'],**kwargs))

    def test_compilation_preserves_state_order_and_masks_identities(self):
        rules=[dict(network='tcp',enabled=False,outboundTag='internet'),
               dict(clients=[self.uid],inboundTag=[self.rid],outboundTag='deny'),
               dict(enabled=True,domain=['full:a.test','domain:b.test','c.test'],outboundTag='internet')]
        before=copy.deepcopy(rules)
        self.change('routing',routing=dict(rules=rules))
        self.assertEqual(self.store.data['routing']['rules'],before)
        compiled=self.store.core.applied['routing']['rules']
        self.assertEqual(compiled,[dict(type='field',ip=RESERVED,outboundTag='deny'),
                                  dict(type='field',user=[client_email(self.user)],inboundTag=[self.rid],
                                       outboundTag='deny'),
                                  dict(type='field',domain=rules[2]['domain'],outboundTag='internet')])
        self.assertNotIn(self.uid,json.dumps(redacted(compiled)))
        self.assertEqual(Store.validate_state(self.store.data,domain='example.org')['routing']['rules'],compiled)
        with self.assertRaises(Invalid):
            self.change('delete-client',client=self.uid)
        self.change('routing',routing=dict(rules=[]))
        self.change('delete-client',client=self.uid)

    def test_invalid_and_disabled_rules_are_atomic(self):
        before=copy.deepcopy(self.store.data)
        for match in (dict(enabled=True),dict(enabled=False),dict(enabled=1,clients=[self.uid]),
                      dict(clients=[]),dict(clients=[{}]),dict(clients=[self.uid]*501),
                      dict(enabled=False,clients=['missing']),dict(clients=[self.rid]),
                      dict(clients=[client_email(self.user)]),dict(user=['raw']),
                      dict(enabled=False,domain=['domain:full:a.test'])):
            with self.subTest(match=match),self.assertRaises(Invalid):
                self.change('routing',routing=dict(rules=[dict(match,outboundTag='deny')]))
        self.assertEqual(before,self.store.data)
