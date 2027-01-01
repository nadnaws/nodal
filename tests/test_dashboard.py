"""Exercise revision changes and interleaved readers without a network."""
import copy
import json
import tempfile
import unittest
from unittest.mock import patch

from test_engine import Fake,Store
from dashboard import Dashboard


class LiveTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=Store(tmp.name,Fake(),'test.invalid')
        self.create('First',8443)
        self.panel=Dashboard(self.store)
        stats=patch('dashboard.quality.snapshot',return_value={'sampled':1,'items':{}})
        self.stats=stats.start()
        self.addCleanup(stats.stop)

    def create(self,name,port):
        self.store.change(dict(action='quick-create',name=name,port=port,confirmed=True,
                               revision=self.store.data['revision']))

    def poll(self,old):
        return self.panel.read(old['revision'],old['cursor'])

    def test_two_readers_and_full_resync(self):
        first=self.panel.read()
        row=self.store.data['items'][0]
        user=row['clients'][0]
        user['down']=user['totalDown']=970
        user['lastOnline']=first['timestamp']*1000
        second=self.panel.read()
        self.assertEqual(self.poll(second)['updates'],[])
        with patch.object(self.store,'view',side_effect=AssertionError('redundant full inventory')):
            changed=self.poll(first)
            self.assertEqual(changed['updates'][0][:4],(0,0,0,970))
            self.assertTrue(changed['updates'][0][-1])
            self.assertNotIn('items',changed)
            self.assertNotIn(user['secret'],json.dumps(changed))
            self.assertNotIn(user['token'],json.dumps(changed))
            self.assertEqual(self.poll(changed)['updates'],[])
            with patch('dashboard.now_ms',return_value=user['lastOnline']+60000):
                self.assertFalse(self.poll(changed)['updates'][0][-1])
        self.stats.assert_called_once()
        self.create('Second',443)
        new=self.poll(first)
        self.assertEqual(len(new['items']),2)
        self.assertNotIn('updates',new)
        self.assertEqual(self.stats.call_count,2)
        self.assertIn('items',self.panel.read(new['revision'],new['cursor']+1))

    def test_small_response_with_many_idle_clients(self):
        users=self.store.data['items'][0]['clients']
        for i in range(299):
            users.append(dict(copy.deepcopy(users[0]),id=f'{i:024x}',name=f'Fixture {i}'))
        first=self.panel.read()
        users[-1]['up']=users[-1]['totalUp']=500
        result=self.poll(first)
        self.assertEqual(len(result['updates']),1)
        self.assertEqual(result['updates'][0][:3],(0,299,500))
        self.assertLess(len(json.dumps(result)),len(json.dumps(first))//50)

    def test_quality_unavailable_does_not_block_dashboard(self):
        self.stats.side_effect=OSError()
        self.assertEqual(self.panel.read()['quality']['items'],{})
        self.assertTrue(self.panel.read()['running'])
