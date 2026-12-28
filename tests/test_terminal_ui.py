"""Exercise the interactive selector without running any host commands."""
import os
import unittest
from unittest.mock import Mock, patch

import cli
import terminal_ui as ui


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.picker = ui.Picker(cli.VERSION, [key for _, key in cli.MENU])
        self.picker.reset()

    def keys(self, *keys):
        for key in keys:
            result = self.picker.key(key)
        return result

    def test_all_shortcuts_and_sections(self):
        numbers = [n for _, section in ui.GROUPS for n in section]
        self.assertEqual(sorted(numbers), list(range(1, len(cli.MENU))))
        self.assertEqual(len(cli.MENU), len(ui.ACTIONS))
        for num in range(len(cli.MENU)):
            self.picker.reset()
            self.assertEqual(self.keys(*str(num), 'enter'), num)
        self.picker.reset()
        self.assertIsNone(self.keys('2', '7', 'enter'))
        self.assertEqual(self.keys('backspace', 'enter'), 2)

    def test_navigation_search_and_return(self):
        self.assertEqual(self.keys('right', 'enter'), 10)
        self.picker.reset()
        self.assertEqual(self.keys('up', 'enter'), 9)
        self.picker.reset()
        self.assertEqual(self.keys('/', *'ssl', 'enter'), 19)
        self.picker.reset('TLS', [(1, 'Panel'), (3, 'View certificates')])
        self.assertIsNone(self.keys('2', 'enter'))
        self.assertEqual(self.keys('backspace', 'down', 'enter'), 3)
        with self.assertRaises(ui.Back):
            self.keys('esc')
        self.picker.reset()
        self.assertEqual(self.keys('enter'), 19)
        self.assertIsNone(self.keys('/', *'zzzzz', 'enter'))
        self.assertEqual(self.keys('esc', 'q'), 0)

    @patch.dict(os.environ, NO_COLOR='1')
    def test_narrow_and_colorless(self):
        self.picker.states = [('TLS', 'Off', False)]
        for size in [(37, 16), (72, 19), (80, 24), (90, 28), (120, 55)]:
            frame = self.picker.draw(*size)
            self.assertIn('Service status', frame)
            self.assertNotIn('38;2;', frame)
            self.assertIn('TLS', frame)
        self.assertIn('Resize', self.picker.draw(30, 9))

    def test_certificate_summary(self):
        with patch.object(cli, 'current', return_value=cli.DEFAULTS.copy()) as config:
            self.assertEqual(cli.tls_remaining(), ('Off', False))
            config.return_value.update(DOMAIN='a.example.org', PANEL_DOMAIN='b.example.org')
            with patch.object(cli.subprocess, 'run') as openssl, patch.object(cli.time, 'time', return_value=0):
                openssl.side_effect = [Mock(stdout=f'notAfter=Jan {day:2} 00:00:00 1970 GMT')
                                       for day in (22, 4, 1, 30)]
                self.assertEqual(cli.tls_remaining(), ('3 days', False))
                self.assertEqual(cli.tls_remaining(), ('Expired', False))

    def test_real_menu_dispatch(self):
        picker = Mock()
        picker.select.side_effect = [19, 3, 0]
        with patch.object(ui, 'supported', return_value=True), patch.object(ui, 'Picker', return_value=picker), \
                patch.object(cli, 'dashboard_states'), patch.object(cli, 'run') as run, \
                patch.object(cli.sys.stdin, 'isatty', return_value=False):
            cli.menu(cli.parser())
        self.assertEqual(run.call_args.args[0].command, 'certs')

    def test_uninstall_confirmation_must_match(self):
        picker = Mock()
        picker.select.return_value = 1
        with patch('builtins.input', return_value='PURGE'), patch('builtins.print'):
            with self.assertRaisesRegex(ValueError, 'cancelled'):
                cli.menu_args('uninstall', picker)

    def test_trusted_only_rejects_any(self):
        picker = Mock()
        picker.select.return_value = 2
        with patch('builtins.input', return_value='ANY'):
            with self.assertRaisesRegex(ValueError, 'restriction'):
                cli.menu_args('allow', picker)
