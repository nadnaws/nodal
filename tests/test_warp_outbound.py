"""Saved-state and live-draft checks for Nodal's one fixed proxy exception."""
import copy
import tempfile
import unittest
from unittest.mock import patch

from test_engine import Store, Fake, Invalid
from engine import initial
import diagnostics

WARP = dict(tag='warp', protocol='warp')


class WarpOutbound(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=Store(tmp.name,Fake(),'example.test')

    def change(self,action,**kw):
        return self.store.change(dict(action=action,revision=self.store.data['revision'],confirmed=True,**kw))

    def apply(self,**cfg):
        self.change('routing',routing=dict({'outbounds':[WARP]},**cfg))

    def test_opt_in_default_unchanged_and_rollback(self):
        before=self.store.config(self.store.data)
        self.apply()
        added=self.store.core.applied
        self.assertEqual(added['routing'],before['routing'])
        self.assertEqual(added['outbounds'][:-1],before['outbounds'])
        self.assertEqual(added['outbounds'][-1],dict(tag='warp',protocol='socks',settings=dict(
                         servers=[dict(address='127.0.0.1',port=40000)])))
        self.assertEqual(Store.validate_state(self.store.data)['outbounds'],added['outbounds'])
        self.apply(rules=[dict(network='tcp',domain=['domain:example.org'],outboundTag='warp')])
        self.assertEqual(self.store.core.applied['routing']['rules'][0]['outboundTag'],'deny')
        self.assertEqual(self.store.core.applied['routing']['rules'][1]['outboundTag'],'warp')
        self.change('rollback',target=self.store.data['revision'])
        self.assertEqual(self.store.core.applied['routing'],before['routing'])
        self.assertEqual(self.store.core.applied['outbounds'],added['outbounds'])

    def test_cannot_customize_loopback_or_forward_udp(self):
        original=copy.deepcopy(self.store.data)
        for extra in (dict(tag='evil'),dict(port=40001),dict(address='192.0.2.1'),dict(server='bad'),
                      dict(protocol='http',address='127.0.0.1',port=40000),
                      dict(protocol='socks',address='::ffff:127.0.0.1',port=40000)):
            config=dict(outbounds=[dict(WARP,**extra)])
            with self.assertRaises(Invalid):
                self.apply(**config)
            with self.assertRaises(Invalid):
                Store.validate_state(dict(initial(),routing=config))
        for net in ('udp','tcp,udp',None):
            rule=dict(port='443')
            if net:
                rule['network']=net
            with self.assertRaises(Invalid):
                self.apply(rules=[dict(rule,outboundTag='warp')])
            for selector,fallback in [(['warp'],'internet'),(['internet'],'warp')]:
                with self.assertRaises(Invalid):
                    self.apply(balancers=[dict(tag='pool',selector=selector,fallbackTag=fallback)],
                               rules=[dict(rule,balancerTag='pool')])
        self.assertEqual(original,self.store.data)

    def test_port_conflicts_in_both_directions_and_backup(self):
        for option in ('sub_port','panel_port'):
            with self.assertRaises(Invalid):
                Store.validate_state(dict(initial(),routing=dict(outbounds=[WARP])),
                                     domain='example.test',**{option:40000})
        self.apply()
        with self.assertRaises(Invalid):
            self.change('quick-create',name='Conflict',port=40000)
        self.apply(outbounds=[])
        self.change('quick-create',name='Free',port=40000)
        with self.assertRaises(Invalid):
            self.apply()

    def test_existing_custom_tag_and_no_implicit_failover(self):
        self.apply(outbounds=[dict(protocol='freedom',tag='warp')],rules=[dict(network='udp',outboundTag='warp')])
        self.assertEqual(self.store.core.applied['outbounds'][-1]['protocol'],'freedom')
        self.apply(rules=[dict(network='tcp',outboundTag='warp')])
        self.assertNotIn('balancers',self.store.core.applied['routing'])
        self.assertNotIn('observatory',self.store.core.applied)
        self.apply(balancers=[dict(tag='optional',strategy='roundRobin',selector=['warp'],fallbackTag='internet')],
                   rules=[dict(network='tcp',balancerTag='optional')])
        self.assertEqual(self.store.core.applied['routing']['balancers'][0]['fallbackTag'],'internet')

    def test_probe_pinned_and_report_private(self):
        self.apply()
        with patch.object(diagnostics.subprocess,'run') as run:
            run.return_value.returncode=0
            run.return_value.stdout=b'204'
            data=self.store.routes.run(self.store,'/api/probe',{'tag':'warp'})
            self.assertTrue(data['alive'])
            self.assertIn('socks5://127.0.0.1:40000',run.call_args.args[0])
        self.assertNotIn('127.0.0.1',str(self.store.routes.report(self.store)))
