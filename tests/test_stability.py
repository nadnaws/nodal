import copy
import json
import tempfile
import unittest
from unittest.mock import patch

import revisions
from engine import DAY, client_email, now_ms
from test_engine import Fake, Invalid, Store


class Stability(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.store = Store(self.folder, Fake(), 'node.invalid', sub_port=9443)
        created = self.change('quick-create', name='private-node', clientName='private-person', port=8443)
        self.ids = {k:created[k] for k in ('id', 'client')}

    @property
    def row(self):
        return self.store.data['items'][0]

    @property
    def user(self):
        return self.row['clients'][0]

    def change(self, action, **kwargs):
        return self.store.change(dict(action=action, confirmed=True, revision=self.store.data['revision'], **kwargs))

    def payload(self):
        return dict(self.store._client_template(self.user), **self.ids)

    def traffic(self, up, down):
        self.store.core.values = [dict(name='user>>>'+client_email(self.user)+'>>>traffic>>>'+key,value=value)
                                  for key,value in [('uplink',up),('downlink',down)]]
        self.store.collect()

    def test_restart_rollback_preserves_counters_rotated_secrets_and_first_use(self):
        self.change('client', **dict(self.payload(), startDays=3, comment='private note'))
        edit = self.change('client', **dict(self.payload(), startDays=0, limit=10000, comment='revised'))
        self.change('rotate', **self.ids)
        self.traffic(34, 78)
        secret, token = self.user['secret'], self.user['token']
        self.change('prefs', subTitle='new title')
        self.store = Store(self.folder, Fake(), 'node.invalid', sub_port=9443)
        restored = self.change('rollback', target=edit['revision'])
        self.assertEqual(self.user['secret'], secret)
        self.assertEqual(self.user['token'], token)
        self.assertEqual(self.user['expiry'], self.user['firstUsed'] + 3*DAY)
        self.assertEqual((self.user['up'], self.user['down'], self.user['comment']), (34,78,'private note'))
        self.assertEqual(self.store.data['prefs']['subTitle'], 'new title')
        self.change('rollback', target=restored['revision'])
        self.assertEqual(self.user['limit'], 10000)
        self.assertEqual(self.user['comment'], 'revised')
        self.assertNotIn('changes', self.store.view())
        for value in (secret, token):
            self.assertNotIn(value, json.dumps(self.store.data['changes']))
        self.assertNotIn('private note', json.dumps(revisions.view(self.store)))

    def test_inbound_and_routing_restore_are_independent(self):
        before = self.store._template(self.row,False)
        edit = self.change('inbound', **dict(before, port=8444, sessionResumption=True))
        self.change('routing',routing=dict(dns=['8.8.8.8']))
        route = self.change('routing',routing=dict(dns=['1.1.1.1']))
        self.change('rollback', target=edit['revision'])
        self.assertEqual(before, self.store._template(self.row,False))
        self.assertEqual(self.store.data['routing']['dns'], ['1.1.1.1'])
        self.change('rollback', target=route['revision'])
        self.assertEqual(self.store.core.applied['dns']['servers'], ['8.8.8.8'])

    def test_stale_references_and_non_reversible_changes_cannot_be_applied(self):
        self.change('routing',routing=dict(rules=[dict(clients=[self.user['id']],outboundTag='deny')]))
        edit = self.change('routing',routing={})
        settings = self.change('client', **dict(self.payload(), name='new name'))
        deleted = self.change('delete-client', **self.ids)
        before = copy.deepcopy(self.store.data)
        for target in (edit['revision'], deleted['revision'], settings['revision'], True, None, '2'):
            with self.assertRaises(Invalid):
                self.change('rollback', target=target)
        self.assertEqual(before, self.store.data)
        self.assertFalse(revisions.view(self.store)['changes'][1]['canRollback'])
        with self.assertRaises(Invalid):
            self.store.change(dict(revision=deleted['revision'],action='rollback',target=edit['revision']))
        with self.assertRaises(Invalid) as stale:
            self.store.change(dict(revision=1,action='rollback',target=edit['revision'],confirmed=True))
        self.assertEqual(stale.exception.code,409)

    def test_failed_commit_cannot_publish_or_record_rollback(self):
        edit = self.change('prefs',level='error')
        before = copy.deepcopy(self.store.data)
        with patch('engine.atomic',side_effect=OSError), self.assertRaises(OSError):
            self.change('rollback',target=edit['revision'])
        self.assertEqual(self.store.data,before)
        self.assertEqual(self.store.core.applied['log']['loglevel'],'error')

    def test_history_bounded_and_backup_rejects_embedded_credentials(self):
        for i in range(35):
            self.change('client', **dict(self.payload(), comment=str(i)))
        self.assertEqual(len(self.store.data['changes']),30)
        state = copy.deepcopy(self.store.data)
        Store.validate_state(state,domain='node.invalid')
        state['changes'][0]['before']['secret']='never'
        with self.assertRaises(Invalid):
            Store.validate_state(state,domain='node.invalid')

    def test_traffic_windows_have_idle_boundaries_and_are_ephemeral(self):
        now = now_ms()
        with patch('engine.now_ms',return_value=now):
            self.traffic(1,3)
            self.traffic(4,5)
        with patch('engine.now_ms',return_value=now+60000),patch('diagnostics.now_ms',return_value=now+60000):
            self.traffic(10,20)
            result = self.store.routes.client_history(self.store,self.ids)
            self.assertEqual([(w['up'],w['down'],w['active']) for w in result['sessions']],
                             [(10,20,True),(5,8,False)])
        self.change('rotate',**self.ids)
        self.assertEqual(self.store.routes.client_history(self.store,self.ids)['sessions'],[])
        self.assertNotIn('sessions',self.store.data)

    def test_preflight_controls_direct_bulk_and_subscription_exports(self):
        self.assertEqual(self.store.view()['items'][0]['compatibility']['level'],'recommended')
        self.row['network']='ws'
        self.assertIsNone(self.store.subscription(self.user['token']))
        for action in ('share','export-links'):
            with self.assertRaises(Invalid):
                self.change(action,**self.ids)

    def test_health_and_report_redaction(self):
        self.change('routing',routing=dict(dns=['9.9.9.9'],outbounds=[dict(tag='private-tag',protocol='freedom')]))
        monitor = self.store.routes
        monitor.sample(self.store.data['routing'],[])
        for stamp, latency in enumerate((17,22,None,43),1):
            monitor._record('private-tag', stamp, latency is not None, latency)
        with patch('health._measure',return_value=(40,10,8)):
            health=monitor.run(self.store,'/api/health',{})
        row=health['outbounds'][-1]
        self.assertEqual((row['successPct'],row['jitterMs'],row['failures']), (75,5,1))
        self.assertEqual(health['dns'][0]['server'],'9.9.9.9')
        report=json.dumps(monitor.report(self.store))
        for value in ('9.9.9.9','1.1.1.1','private-','node.invalid',self.user['token'],self.user['secret'],*self.ids.values()):
            self.assertNotIn(value,report)
        self.assertIn('tlsMs',report)
        self.assertIn('successPct',report)
