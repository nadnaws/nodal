"""Local tests for accounting, rollback and API isolation in 0.6.0."""
import json
import tempfile
import unittest
from unittest.mock import patch, Mock

import engine
import telemetry
from test_engine import Fake, Store


class MeterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.core=Fake()
        self.store=Store(self.tmp.name,self.core,'example.org')
        self.row=self.change('quick-create',name='Server',port=8443)
        self.id=self.row['id']
        self.uid=self.row['client']

    def change(self,action,**parts):
        return self.store.change(dict(revision=self.store.data['revision'],action=action,confirmed=True,**parts))

    def traffic(self,n):
        self.core.values=[dict(name='user>>>'+self.uid+'@nodal.local>>>traffic>>>uplink',value=n)]
        self.store.tick()
        self.assertFalse(self.store.warning)

    def test_counter_deltas_no_double_charge_on_failure(self):
        meter=telemetry.Counters('unused','unix:///tmp/example.sock')
        with patch.object(meter,'read',side_effect=[{'a':100},OSError,{'a':135},{'a':135},{'a':7},{'a':9}]):
            self.assertEqual(meter.sample(),[dict(name='a',value=100)])
            with self.assertRaises(OSError):
                meter.sample()
            self.assertEqual(meter.sample()[0]['value'],35)
            self.assertEqual(meter.sample(),[])
            self.assertEqual(meter.sample()[0]['value'],7)
            meter.close()
            self.assertEqual(meter.sample()[0]['value'],9)

    def test_cli_fallback_does_not_reset(self):
        meter=telemetry.Counters('unused','unix:///tmp/example.sock')
        with patch('telemetry.grpc',None),patch('telemetry.subprocess.run') as call:
            call.return_value.stdout=b'{"stat":[{"name":"a","value":"4"}]}'
            self.assertEqual(meter.sample()[0]['value'],4)
            self.assertEqual(meter.sample(),[])
            self.assertNotIn('-reset',call.call_args.args[0])

    def test_background_writes_and_manual_flush(self):
        with patch('engine.time.monotonic', return_value=100) as clock, \
                patch('engine.atomic', wraps=engine.atomic) as write, \
                patch.object(self.store,'config',wraps=self.store.config) as config:
            self.traffic(42)
            self.assertEqual(write.call_count,1)
            for _ in range(5):
                clock.return_value+=5
                self.traffic(1)
            self.assertEqual(write.call_count,1)
            clock.return_value+=5
            self.traffic(0)
            self.assertEqual(write.call_count,2)
            self.assertEqual(config.call_count,0)
            self.traffic(2)
            self.store.collect()
            self.assertEqual(write.call_count,3)
            self.assertEqual(json.loads(self.store.path.read_text()),self.store.data)

    def test_limits_always_durable_and_hard_expiry(self):
        self.change('new-client',id=self.id,name='Other',limit=0,expiry=0,enabled=True)
        self.change('client',id=self.id,client=self.uid,name='One',limit=10,expiry=0,enabled=True)
        with patch.object(self.core,'apply',wraps=self.core.apply) as apply:
            for n in (5,3,2):
                self.traffic(n)
                self.assertEqual(json.loads(self.store.path.read_text()),self.store.data)
            self.assertTrue(apply.call_args.kwargs['force'])
            self.assertEqual(len(self.core.applied['inbounds'][0]['settings']['clients']),1)

    def test_live_handler_and_reload_fallback(self):
        core=engine.Core('unused',self.tmp.name)
        core.applied={'inbounds':[]}
        core.child=Mock()
        core.child.poll.return_value=None
        new={'inbounds':[{}]}
        with patch('engine.subprocess.run'),patch('engine.hotcore.apply',return_value=True) as hot, \
                patch.object(core,'stop') as stop,patch.object(core,'launch') as launch:
            self.assertEqual(core.apply(new),'live')
            self.assertEqual(json.loads(core.file.read_text()),new)
            stop.assert_not_called()
            hot.return_value=False
            self.assertEqual(core.apply({'inbounds':[]}),'restart')
            stop.assert_called_once()
            launch.assert_called_once()

    def test_deletion_can_explicitly_disconnect(self):
        for immediate in (True,False):
            self.change('new-client',id=self.id,name='Guest',enabled=True,limit=0,expiry=0)
            uid=self.store.data['items'][0]['clients'][-1]['id']
            with patch.object(self.core,'apply',wraps=self.core.apply) as apply:
                self.change('delete-client',id=self.id,client=uid,disconnectNow=immediate)
                self.assertIs(apply.call_args.kwargs['force'],immediate)

    def test_management_never_uses_tcp(self):
        api=self.store.config(self.store.data)['api']
        self.assertTrue(api['listen'].startswith('/'))
        self.assertTrue(api['listen'].endswith('/xray.sock,0600'))
        self.assertIn('HandlerService',api['services'])
        self.assertTrue(self.core.addr.startswith('unix:///'))
