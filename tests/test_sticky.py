"""Pool policies and lease handling without starting a child or issuing network requests."""
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from test_engine import Fake, Invalid, Store, initial
import diagnostics
import sticky


def pool(**kwargs):
    return dict(dict(tag='group', strategy='sticky', selector=['internet', 'other']), **kwargs)


def policy(*pools, **kwargs):
    return dict(outbounds=[dict(tag='other', protocol='freedom')], balancers=list(pools), **kwargs)


def compile_policy(*pools, **kwargs):
    return Store.validate_state(dict(initial(), routing=policy(*pools, **kwargs)))


class StickyConfig(unittest.TestCase):
    def test_private_native_services_and_fallback(self):
        regular = compile_policy(pool(strategy='leastPing'), autoBenchmark=True)
        self.assertNotIn('RoutingService', regular['api']['services'])
        config = compile_policy(pool(), pool(tag='two', selector=['internet'], fallbackTag='other'))
        self.assertEqual(config['api']['services'].count('RoutingService'), 1)
        self.assertEqual(config['api']['services'].count('ObservatoryService'), 1)
        self.assertEqual(config['observatory']['subjectSelector'], ['internet', 'other'])
        first, second = config['routing']['balancers']
        self.assertEqual(first['strategy'], dict(type='leastPing', settings={}))
        self.assertNotEqual(first, regular['routing']['balancers'][0])
        self.assertEqual(first['fallbackTag'], 'deny')
        self.assertEqual(second['fallbackTag'], 'other')
        self.assertNotIn('observatory', compile_policy(autoBenchmark=False))

    def test_policy_bounds(self):
        for value in (0, 1, 'false', None, []):
            with self.subTest(value=value), self.assertRaises(Invalid):
                compile_policy(autoBenchmark=value)
        for key, high in [('cooldown', 3600), ('marginMs', 1000)]:
            for value in (0, high):
                compile_policy(pool(**{key: value}))
            for value in (True, 1.1, -1, high + 1, '0', None):
                with self.subTest(key=key, value=value), self.assertRaises(Invalid):
                    compile_policy(pool(**{key: value}))
            with self.assertRaises(Invalid):
                compile_policy(pool(strategy='roundRobin', **{key: 10}))


class StickyState(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.core = Fake()
        self.store = Store(temp.name, self.core)
        self.core.child = object()
        self.core.socket_path = Path(temp.name) / 'xray.sock'
        # Use real hard links and a stand-in inode. Only the RPC is mocked.
        self.core.socket_path.write_text('old')
        self.install(pool())
        self.router = self.store.routes.sticky
        self.now = 1000
        clock = patch.object(sticky, 'time')
        fake = clock.start()
        self.addCleanup(clock.stop)
        fake.time.side_effect = fake.monotonic.side_effect = lambda: self.now
        self.calls = []
        rpc = patch.object(diagnostics, '_rpc', side_effect=self.record)
        self.rpc = rpc.start()
        self.addCleanup(rpc.stop)

    def tearDown(self):
        self.core.stop()
        timer = self.router._timer
        if timer:
            timer.cancel()
            timer.join(2)

    def install(self, *pools):
        self.store.data['routing'] = policy(*pools, probeInterval=10)
        self.core.apply(self.store.config(self.store.data))

    def record(self, alias, method, message):
        self.assertFalse(self.store.lock._is_owned())
        self.assertNotEqual(alias, self.core.socket_path)
        self.assertTrue(alias.samefile(self.core.socket_path))
        self.assertEqual(method, sticky.OVERRIDE)
        wire = dict(diagnostics._unpack(message))
        self.calls.append((wire[1].decode(), wire[2].decode()))

    def update(self, a, b, age=0):
        events = [(tag, self.now-age, ms is not None, ms)
                  for tag, ms in [('internet', a), ('other', b), ('outsider', 0)]]
        self.router.update(self.store, self.core.child, self.core.applied, events)
        self.assertFalse(list(self.core.socket_path.parent.glob('.????????')))

    def view(self):
        return self.router.view(self.store)[0]

    def test_cooldown_then_margin_and_immediate_failure(self):
        self.update(5, 80)
        self.now += 119
        self.update(90, 10)
        self.assertEqual(self.view(), dict(tag='group', selected='internet', cooldownRemaining=1))
        self.now += 1
        self.update(50, 26)
        self.assertEqual(self.calls, [('group', 'internet')])
        self.update(50, 25)
        self.assertEqual(self.view()['selected'], 'other')
        self.assertEqual(self.view()['cooldownRemaining'], 120)
        self.update(500, None)
        self.update(None, None)
        self.update(None, None)
        self.assertEqual(self.view()['selected'], '')
        self.assertEqual(self.calls[-3:], [('group', 'other'), ('group', 'internet'), ('group', '')])

    def test_independent_pools_no_flapping_on_ties(self):
        self.install(pool(), pool(tag='fast', cooldown=0, marginMs=0), pool(tag='plain', strategy='leastPing'))
        self.update(10, 11)
        self.update(11, 10)
        self.update(10, 10)
        self.assertEqual(self.calls, [('group', 'internet'), ('fast', 'internet'), ('fast', 'other')])
        self.assertEqual(len(self.router.view(self.store)), 2)

    def test_missing_stale_or_future_observations_release(self):
        for events in [None, [], [('internet', self.now-100, True, 1)], [('other', self.now+100, True, 2)]]:
            self.update(15, 30)
            self.router.update(self.store, self.core.child, self.core.applied, events)
            self.assertEqual(self.calls[-1], ('group', ''))
            self.assertEqual(self.view()['cooldownRemaining'], 0)
            self.assertIsNone(self.router._timer)

    def test_uncertain_writes_are_cleared_and_retried(self):
        self.rpc.side_effect = OSError()
        self.update(12, 18)
        self.assertEqual(self.view()['selected'], '')
        self.update(None, None)
        self.assertEqual(self.rpc.call_count, 2)
        self.rpc.side_effect = self.record
        self.update(None, None)
        self.assertEqual(self.calls, [('group', '')])

    def test_observer_errors_fall_back_even_with_recent_manual_readings(self):
        monitor = self.store.routes
        with patch.object(diagnostics, 'observe', return_value=[('other', self.now, True, 25)]):
            monitor.observe(self.store)
        self.assertEqual(self.view()['selected'], 'other')
        monitor._record('internet', self.now + 1, True, 1, manual=True)
        with patch.object(diagnostics, 'observe', side_effect=ValueError()):
            monitor.observe(self.store)
        self.assertEqual(self.calls, [('group', 'other'), ('group', '')])
        self.assertEqual(self.view()['selected'], '')

    def test_hot_apply_during_rpc_reconciles_uncertain_override(self):
        def hot_apply(*args):
            self.record(*args)
            with self.store.lock:
                self.core.applied = dict(self.core.applied)

        self.rpc.side_effect = hot_apply
        self.update(15, 30)
        self.assertEqual(self.view()['selected'], '')
        self.rpc.side_effect = self.record
        self.update(None, None)
        self.assertEqual(self.calls, [('group', 'internet'), ('group', '')])

    def test_failed_link_never_uses_the_reusable_socket_name(self):
        with patch.object(sticky.os, 'link', side_effect=OSError()):
            self.update(1, 9)
        self.assertFalse(self.rpc.called)
        self.assertEqual(self.view()['selected'], '')
        self.update(1, 9)
        self.assertEqual(self.view()['selected'], 'internet')

    def test_stale_config_and_replaced_child_cannot_affect_successor(self):
        child, config = self.core.child, self.core.applied
        self.router.update(self.store, object(), config, [('internet', self.now, True, 1)])
        self.router.update(self.store, child, dict(config), [('internet', self.now, True, 1)])
        self.assertFalse(self.rpc.called)

        def replace(alias, method, message):
            self.record(alias, method, message)
            with self.store.lock:
                self.core.child = object()
                self.core.socket_path.unlink()
                self.core.socket_path.write_text('new')
            self.assertEqual(alias.read_text(), 'old')

        self.rpc.side_effect = replace
        self.update(7, 8)
        self.assertEqual(self.view()['selected'], '')
        self.rpc.side_effect = self.record
        self.update(8, 7)
        self.router.update(self.store, child, config, None)
        self.assertEqual(self.view()['selected'], 'other')
        self.core.stop()
        self.assertEqual(self.view()['selected'], '')

    def test_watchdog_releases_without_further_samples(self):
        released = threading.Event()

        def notify(*args):
            self.record(*args)
            if self.calls[-1] == ('group', ''):
                released.set()

        self.rpc.side_effect = notify
        with patch.object(sticky, 'WATCHDOG', .05):
            self.update(15, 10)
            self.assertTrue(released.wait(2))
            with self.router._writer:
                self.assertEqual(self.view()['selected'], '')
                self.assertIsNone(self.router._timer)
