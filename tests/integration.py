from test_engine import Store, Fake, sample
import tempfile, threading, subprocess, secrets
from test_nodal import server, metrics, fixture, Path, json, time
from unittest.mock import patch

# Both clients use the real HTTP handlers, with no DNS or HTTPS probes leaving the fixture.
with tempfile.TemporaryDirectory() as tmp, patch('health._measure',return_value=(25,12,8)), \
     patch('warp.compare',side_effect=AssertionError('Unexpected live WARP request')) as warp_check:
    directory=Path(tmp)
    store=Store(tmp,Fake(),'test.invalid',sub_port=9443)
    sample(store)
    salt=secrets.token_bytes(16)
    pin='064928'
    with server.make_server(salt+server.derive(pin,salt),store,0) as srv:
        srv.monitor=metrics.Monitor(fixture(directory))
        # Run the real sampler with distinct timestamps and changing counters so
        # the chart must distinguish the two measurements without sleeping.
        now=int(time.time())
        with patch('metrics.time.monotonic',side_effect=[100,105,110]):
            for i,(rx,tx) in enumerate([(1,2),(6,12),(16,17)]):
                (directory/'stat').write_text('cpu '+str(20+i*10)+' 0 10 70 0 0 0 0 0 0\ncpu0 0\ncpu1 0\n')
                (directory/'net/dev').write_text(f'first\nsecond\neth0: {rx*1024} 0 0 0 0 0 0 0 {tx*1024}\n')
                with patch('metrics.time.time',return_value=now-10+i*5):
                    srv.monitor.sample()
        thread=threading.Thread(target=srv.serve_forever,daemon=True)
        thread.start()
        try:
            subprocess.run(['node',str(Path(__file__).with_name('client.cjs')),'http://127.0.0.1:'+str(srv.server_port),pin],check=True,timeout=12)
            import os
            if os.getenv('NODAL_CHROME')=='1':
                subprocess.run(['node',str(Path(__file__).with_name('browser.cjs')),'http://127.0.0.1:'+str(srv.server_port),pin],check=True,timeout=90)
            warp_check.assert_not_called()
        finally:
            srv.shutdown()
