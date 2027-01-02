"""Simulate WARP enrollment and local health checks without touching the host."""
import contextlib
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch, Mock
import unittest
import xml.etree.ElementTree as ET
import cli
import warp_setup as ws


def trace():
    return dict(direct=dict(ip='192.0.2.2',country='SG',ms=33,ok=True,warp=False),
                warp=dict(ip='192.0.2.4',country='SG',ms=22,ok=True,warp=True))


class LiveStats(unittest.TestCase):
    def test_cli_max(self):
        with patch('control._request',return_value={'limit':32,'burstLimit':1000}) as exchange:
            with contextlib.redirect_stdout(io.StringIO()) as output:
                cli.run(cli.parser().parse_args(['warp','max','1000']))
            self.assertIn('base=32 max=1000',output.getvalue())
            exchange.assert_called_once_with(b'warp-max 1000',25)
            for args in (['max'], ['max','1001'], ['max','-1'], ['setup','1000'], ['max','1000','--watch']):
                with self.assertRaises(ValueError):
                    cli.run(cli.parser().parse_args(['warp',*args]))
            self.assertEqual(exchange.call_count,1)

    def test_cli_live_stats(self):
        row=dict(state='busy',active=48,effectiveLimit=48,limit=32,burstLimit=48,queued=2,
                 peak=48,rejected=12,rejectedLastMinute=0,retries=1,rescued=4,disconnects=1,
                 recoveries=1,lastReason='private')
        output=io.StringIO()
        with patch('control.warp_stats',return_value=row) as stats, contextlib.redirect_stdout(output):
            cli.run(cli.parser().parse_args(['warp','stats']))
            stats.assert_called_once_with()
            with patch.object(ws.time,'sleep',side_effect=KeyboardInterrupt) as wait:
                cli.run(cli.parser().parse_args(['warp','stats','--watch']))
                wait.assert_called_once_with(2)
            row['active']='private'
            with self.assertRaises(ValueError):
                ws.stats()
        self.assertEqual(output.getvalue().count('busy 48/48 base=32 max=48'),2)
        self.assertIn('rejected_60s=0',output.getvalue())
        self.assertNotIn('private',output.getvalue())

    def test_inactive_and_invalid_args(self):
        with patch('control.warp_stats',return_value=None), contextlib.redirect_stdout(io.StringIO()) as output:
            ws.stats()
            self.assertIn('guard is inactive',output.getvalue())
            with self.assertRaises(ValueError):
                cli.run(cli.parser().parse_args(['warp','setup','--watch']))


class Setup(unittest.TestCase):
    def setUp(self):
        stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        folder=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        for key,name in [('ROOT','state'),('KEY','test.gpg'),('REPO','repo.list')]:
            stack.enter_context(patch.object(ws,key,folder/name))
        self.stdout=stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(patch.object(ws.sys.stdin,'isatty',return_value=True))
        stack.enter_context(patch.object(ws.sys.stdout,'isatty',return_value=True))
        self.run=stack.enter_context(patch.object(ws.subprocess,'run'))
        self.which=stack.enter_context(patch.object(ws.shutil,'which',return_value=None))
        self.compare=stack.enter_context(patch.object(ws.warp,'compare',return_value=trace()))
        self.hide=stack.enter_context(patch.object(ws.getpass,'getpass',side_effect=['user.access','sensitive&hidden']))
        self.input=stack.enter_context(patch('builtins.input',side_effect=['3','test-team']))
        stack.enter_context(patch('socket.create_connection'))
        self.arch=stack.enter_context(patch.object(ws.platform,'machine',return_value='x86_64'))
        self.release=stack.enter_context(patch.object(ws.platform,'freedesktop_os_release',
            return_value={'ID':'ubuntu','VERSION_ID':'22.04','VERSION_CODENAME':'jammy'}))
        self.fetch=stack.enter_context(patch.object(ws.subprocess,'check_output',side_effect=[b'key',b'valid key']))

    def test_resolute_and_lts_minimal_images(self):
        for version, code in [('22.04','jammy'),('24.04','noble'),('26.04','resolute')]:
            self.release.return_value={'ID':'ubuntu','VERSION_ID':version}
            self.assertEqual(ws._suite(),code)
            self.release.return_value['VERSION_CODENAME']=code
            self.assertEqual(ws._suite(),code)

    def test_stonking_plus_requires_opt_in(self):
        self.release.return_value={'ID':'ubuntu','VERSION_ID':'26.10','VERSION_CODENAME':'stonking'}
        self.input.side_effect=['2']
        confirm=Mock(return_value=False)
        ws.setup(confirm)
        confirm.assert_called_once()
        self.hide.assert_not_called()
        self.fetch.assert_not_called()
        self.run.assert_not_called()
        self.assertFalse(ws.REPO.exists())
        with self.assertRaisesRegex(ValueError,'26.10'):
            ws._install()
        calls=self.consumer('2')
        command=self.run.side_effect
        self.run.side_effect=lambda args,**kw: command(args,**kw) if args[0]!='apt-get' else None
        confirm=Mock(side_effect=[True,True])
        ws.setup(confirm)
        self.assertEqual(confirm.call_count,2)
        self.assertIn('https://pkg.cloudflareclient.com/ resolute main',ws.REPO.read_text())
        self.assertIn('cloudflare-mesh',str(self.run.call_args_list))
        self.assertEqual(calls[-1],['connect'])
        self.compare.assert_called_once()

    def test_unknown_or_mismatched_platform_stops_before_secrets(self):
        for distro,version,code,arch in [('ubuntu','26.10','stonking','aarch64'),
                ('ubuntu','26.10','resolute','x86_64'),('ubuntu','26.04','stonking','x86_64'),
                ('ubuntu','27.04','unknown','x86_64'),('debian','13','trixie','x86_64')]:
            self.release.return_value={'ID':distro,'VERSION_ID':version,'VERSION_CODENAME':code}
            self.arch.return_value=arch
            self.input.side_effect=['3']
            with self.assertRaisesRegex(ValueError,'WARP setup unavailable'):
                ws.setup(lambda _:True)
        self.hide.assert_not_called()
        self.run.assert_not_called()
        self.fetch.assert_not_called()

    def test_fresh_headless_proxy(self):
        with patch.object(ws.ROOT.__class__,'lstat',return_value=SimpleNamespace(st_uid=0,st_mode=0o040700)):
            ws.setup(lambda _:True)
        path=ws.ROOT/'mdm.xml'
        self.assertEqual(path.stat().st_mode&0o777,0o600)
        fields=list(ET.fromstring(path.read_bytes()))
        config={k.text:v.text for k,v in zip(fields[::2],fields[1::2])}
        self.assertEqual(config['organization'],'test-team')
        self.assertEqual(config['auth_client_secret'],'sensitive&hidden')
        self.assertEqual((config['service_mode'],config['warp_tunnel_protocol'],config['proxy_port']),
                         ('proxy','masque','40000'))
        self.assertIn('signed-by=',ws.REPO.read_text())
        self.assertIn('jammy main',ws.REPO.read_text())
        self.assertIn('cloudflare-mesh',str(self.run.call_args_list))
        self.assertNotIn('sensitive',self.stdout.getvalue()+str(self.run.call_args_list))
        self.compare.assert_called_once()

    def test_existing_and_cancel(self):
        ws.setup(lambda _:False)
        self.which.return_value='/usr/bin/warp-cli'
        ws.setup(None)
        self.which.return_value=None
        ws.ROOT.mkdir()
        ws.setup(None)
        self.hide.assert_not_called()
        self.fetch.assert_not_called()
        self.run.assert_not_called()
        self.compare.assert_not_called()

    def test_no_overwrite_or_credential_injection(self):
        ws.REPO.write_bytes(b'other')
        with self.assertRaises(ValueError):
            ws._install()
        self.assertEqual(ws.REPO.read_bytes(),b'other')
        ws.KEY.symlink_to(ws.REPO)
        with self.assertRaises(FileExistsError):
            ws._create(ws.KEY,b'new',0o600)
        self.assertEqual(ws.REPO.read_bytes(),b'other')
        for inputs in [('team.cloud','id','secret'),('team','id',''),('team','\n','secret')]:
            with self.assertRaises(ValueError):
                ws._profile(*inputs)

    def test_cli_and_failed_verification(self):
        cli.run(cli.parser().parse_args(['warp','check']))
        self.assertIn('WARP verified',self.stdout.getvalue())
        for which,change in [('direct',dict(warp=True)),('warp',dict(ok=False)),
                              ('warp',dict(warp=False)),('warp',dict(ip='192.0.2.2'))]:
            result=trace()
            result[which].update(change)
            self.compare.return_value=result
            with self.assertRaises(ValueError) as error:
                ws.check()
            if which == 'warp' and (not result['warp']['ok'] or not result['warp']['warp']):
                self.assertIn('sudo nodal warp health', str(error.exception))

    def test_health_is_local_filtered_and_redacted(self):
        fatal = b'proxy: Socks greeting failed and connection error is fatal error=Fatal(StreamLimitHit)\n'
        replies = {
            ('/usr/bin/warp-cli','--no-ansi','--no-paginate','status'):
                b'Status update: Connected\nDevice ID: sensitive-id\n',
            ('/usr/bin/warp-cli','--no-ansi','--no-paginate','registration','show'):
                b'Account type: Unlimited\nLicense: sensitive-license\n',
            ('ss','-Hnlt4','src','127.0.0.1:40000'):
                b'LISTEN 0 128 127.0.0.1:40000 0.0.0.0:*\n',
            ('ss','-Hnt4','state','established','dst','127.0.0.1:40000'):
                b'0 0 127.0.0.1:48001 127.0.0.1:40000\n0 0 127.0.0.1:48002 127.0.0.1:40000\n',
            ('journalctl','-u','warp-svc.service','--since','10 minutes ago','-n','2000',
             '--no-pager','--quiet','-o','cat'):
                fatal * 2 + b'caused by: Fatal(StreamLimitHit)\ntrace: StreamLimitHit\n'
                b'proxy: Socks greeting failed and connection error is fatal error=Fatal(Other)\n'
                b'connect to upstream timed out sensitive-host\nDisconnected(InternalTunnelError)\n'
                b'Disconnected(Manual)\n'
        }
        def command(args, **kwargs):
            self.assertEqual(kwargs['stdin'], ws.subprocess.DEVNULL)
            self.assertEqual(kwargs['stderr'], ws.subprocess.DEVNULL)
            self.assertLessEqual(kwargs['timeout'], 5)
            return SimpleNamespace(returncode=0, stdout=replies.pop(tuple(args)))
        self.run.side_effect = command
        cli.run(cli.parser().parse_args(['warp','health']))
        self.assertFalse(replies)
        self.compare.assert_not_called()
        ws.socket.create_connection.assert_not_called()
        output = self.stdout.getvalue()
        self.assertIn('Connected', output)
        self.assertIn('WARP+ Unlimited', output)
        self.assertIn('Listening on 127.0.0.1:40000  yes', output)
        self.assertIn('Established TCP connections to 127.0.0.1:40000 (all processes)  2', output)
        self.assertIn('StreamLimitHit)  2', output)
        self.assertIn('Upstream connection timeouts  1', output)
        self.assertIn('InternalTunnelError)  1', output)
        self.assertIn('lower both Regular stream limit and Adaptive maximum', output)
        for value in ('sensitive', '48001', 'Fatal(Other)', 'caused by'):
            self.assertNotIn(value, output)

    def test_health_missing_tools_timeouts_and_failed_journal(self):
        self.run.side_effect = [FileNotFoundError(), ws.subprocess.TimeoutExpired(['sensitive'], 4),
                                FileNotFoundError(), FileNotFoundError(),
                                SimpleNamespace(returncode=1, stdout=b'sensitive-journal')]
        ws.health()
        output = self.stdout.getvalue()
        self.assertIn('WARP status  unavailable    Plan  unavailable', output)
        self.assertIn('Listening on 127.0.0.1:40000  unavailable', output)
        self.assertIn('(all processes)  unavailable', output)
        self.assertIn('Journal unavailable', output)
        self.assertNotIn('StreamLimitHit', output)
        self.assertNotIn('sensitive', output)

    def test_health_menu_empty_journal_and_disconnected(self):
        self.input.side_effect = ['3']
        self.run.side_effect = [SimpleNamespace(returncode=0, stdout=row) for row in (
            b'Status update: Disconnected\nReason: sensitive-id\n',
            b'Account type: sensitive-team\n', b'', b'', b'')]
        cli.menu_action(cli.parser(), 'WARP outbound', 'warp')
        output = self.stdout.getvalue()
        self.assertIn('Disconnected', output)
        self.assertIn('Plan  unknown', output)
        self.assertNotIn('sensitive', output)
        self.assertIn('Listening on 127.0.0.1:40000  no', output)
        self.assertIn('(all processes)  0', output)
        self.assertIn('StreamLimitHit)  0', output)
        self.assertIn('Verify warp-svc', output)
        self.assertNotIn('refused new streams', output)
        self.compare.assert_not_called()
        self.assertEqual(cli.parser().parse_args(['warp']).action, 'check')

    def test_cli_port_conflict(self):
        with patch.object(cli,'exclusive',return_value=contextlib.nullcontext()), \
             patch.object(cli,'current',return_value=cli.DEFAULTS), \
             patch.object(cli,'read_file',return_value=b'{"items":[{"port":40000}]}'):
            with self.assertRaisesRegex(ValueError,'40000'):
                cli.run(cli.parser().parse_args(['warp','setup']))
        self.run.assert_not_called()

    def consumer(self,choice,unlimited=True,initial=None,status='Disconnected'):
        self.input.side_effect=[choice]
        self.hide.side_effect=['test-key-12345']
        calls=[]
        def command(args,**kwargs):
            if args[0]=='systemctl':
                return
            self.assertEqual(args[:3],['/usr/bin/warp-cli','--no-ansi','--no-paginate'])
            self.assertEqual(kwargs['stderr'],ws.subprocess.DEVNULL)
            # Fresh setup needs explicit consent on each noninteractive CLI call.
            if not self.which.return_value:
                self.assertEqual(args[3],'--accept-tos')
                calls.append(args[4:])
            else:
                self.assertNotIn('--accept-tos',args)
                calls.append(args[3:])
            output=b'Success'
            if args[-1]=='settings':
                output=b'(consumer overrides)    Mode: WarpProxy on port 40000\n(network policy) WARP tunnel protocol: MASQUE\n'
                if initial and ['mode','proxy'] not in calls:
                    output=initial
            if args[-1]=='status':
                output=('Status update: '+status+'\nReason: Manual Disconnection\n').encode()
            if args[-2:]==['registration','show']:
                paid=unlimited and any('license' in arg for arg in calls)
                output=b'Account type: Unlimited\nLicense: test-key-12345' if paid else b'Account type: Free'
            return SimpleNamespace(stdout=output,returncode=0)
        self.run.side_effect=command
        return calls

    def test_personal_plus(self):
        calls=self.consumer('2')
        with patch.object(ws,'_install') as install:
            ws.setup(lambda _:True)
        install.assert_called_once()
        self.assertEqual(calls[0],['registration','new'])
        self.assertIn(['mode','proxy'],calls)
        self.assertIn(['proxy','port','40000'],calls)
        self.assertIn(['tunnel','protocol','set','MASQUE'],calls)
        self.assertIn(['registration','license','test-key-12345'],calls)
        self.assertEqual(calls[-2:],[['settings'],['connect']])
        self.assertEqual(calls.count(['registration','show']),2)
        self.assertNotIn('test-key',self.stdout.getvalue())
        self.assertFalse(ws.ROOT.exists())
        self.compare.assert_called_once()

    def test_personal_free_no_secrets(self):
        calls=self.consumer('1')
        with patch.object(ws,'_install'):
            ws.setup(lambda _:True)
        self.hide.assert_not_called()
        self.assertEqual(calls[-2:],[['settings'],['connect']])
        self.compare.assert_called_once()

    def test_no_silent_free_fallback(self):
        calls=self.consumer('2',unlimited=False)
        with patch.object(ws,'_install'), self.assertRaisesRegex(ValueError,'Unlimited'):
            ws.setup(lambda _:True)
        self.assertNotIn(['connect'],calls)
        self.compare.assert_not_called()

    def test_fail_closed_on_non_proxy(self):
        self.input.side_effect=['2']
        with patch.object(ws,'_install'),patch.object(ws,'_client',return_value='Mode: Warp') as command:
            with self.assertRaisesRegex(ValueError,'Refusing to connect'):
                ws.setup(lambda _:True)
            self.assertFalse(any(c.args==('connect',) for c in command.call_args_list))
        self.hide.assert_not_called()
        self.compare.assert_not_called()

    def test_existing_personal_proxy_upgrades_without_reregistering(self):
        ws.ROOT.mkdir()
        self.which.return_value='/usr/bin/warp-cli'
        calls=self.consumer('2')
        with patch.object(ws,'_install',side_effect=AssertionError):
            ws.setup(lambda _:True)
        self.assertFalse(any('new' in args or '--accept-tos' in args for args in calls))
        self.assertEqual(calls[-1],['connect'])
        self.assertIn(['registration','license','test-key-12345'],calls)

    def test_resume_disconnected_consumer(self):
        ws.ROOT.mkdir()
        self.which.return_value='/usr/bin/warp-cli'
        calls=self.consumer('2',initial=b'(default)       Mode: Warp\n(network policy) WARP tunnel protocol: MASQUE\n')
        with patch.object(ws.socket,'socket'),patch.object(ws,'_install',side_effect=AssertionError):
            ws.setup(lambda _:True)
        self.assertNotIn(['registration','new'],calls)
        self.assertIn(['mode','proxy'],calls)
        self.assertIn(['proxy','port','40000'],calls)
        self.assertIn(['tunnel','protocol','set','MASQUE'],calls)
        self.assertEqual(calls[-1],['connect'])
        self.compare.assert_called_once()

    def test_resume_declined_active_and_custom_profiles_untouched(self):
        ws.ROOT.mkdir()
        self.which.return_value='/usr/bin/warp-cli'
        for source,status in [('default','Connected'),('consumer overrides','Disconnected'),
                              ('default','Disconnected')]:
            calls=self.consumer('2',initial=f'({source}) Mode: Warp'.encode(),status=status)
            ws.setup(lambda _:False)
            self.assertTrue(all(call in (['settings'],['registration','show'],['status']) for call in calls))
        self.hide.assert_not_called()
        self.compare.assert_not_called()

    def test_resume_rechecks_state_before_switch(self):
        ws.ROOT.mkdir()
        self.which.return_value='/usr/bin/warp-cli'
        calls=self.consumer('2',initial=b'(default) Mode: Warp')
        with patch.object(ws,'_existing_mode',side_effect=['resume',None]),self.assertRaisesRegex(ValueError,'state changed'):
            ws.setup(lambda _:True)
        self.assertFalse(calls)

    def test_ambiguous_or_wrong_proxy_is_refused(self):
        for text in ['Mode: WarpProxy on port 40001', 'Ignored Mode: WarpProxy on port 40000',
                     'Mode: Warp\nMode: WarpProxy on port 40000']:
            self.assertFalse(ws._proxy_mode(text))

    def test_safe_step_error(self):
        self.run.return_value=SimpleNamespace(returncode=1,stdout=b'secret',stderr=b'secret')
        with self.assertRaisesRegex(ValueError,'local proxy mode') as error:
            ws._client('mode','proxy')
        self.assertNotIn('secret',str(error.exception))

    def test_existing_zero_trust_untouched(self):
        ws.ROOT.mkdir()
        (ws.ROOT/'mdm.xml').write_text('existing')
        self.which.return_value='/usr/bin/warp-cli'
        ws.setup(None)
        self.input.assert_not_called()
        self.run.assert_not_called()
        self.assertEqual((ws.ROOT/'mdm.xml').read_text(),'existing')

    def test_secret_not_echoed_by_failure_or_timeout(self):
        self.hide.side_effect=['test-key-12345','test-key-12345']
        self.run.side_effect=[SimpleNamespace(returncode=1,stderr=b'test-key-12345'),
                              ws.subprocess.TimeoutExpired(['test-key-12345'],35)]
        for _ in range(2):
            with self.assertRaises(ValueError) as error:
                ws._activate_plus(ws._client)
            self.assertNotIn('test-key',str(error.exception))
        self.assertNotIn('test-key',self.stdout.getvalue())

    def test_decline_terms_and_no_echo_fallback(self):
        self.input.side_effect=['2']
        ws.setup(lambda _:False)
        self.hide.assert_not_called()
        self.run.assert_not_called()
        self.fetch.assert_not_called()
        self.hide.side_effect=ws.getpass.GetPassWarning()
        with self.assertRaisesRegex(ValueError,'hide input'):
            ws._activate_plus(ws._client)
        self.run.assert_not_called()
