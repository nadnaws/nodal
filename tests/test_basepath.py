"""Exercise the panel path on real HTTPS, private recovery and subscription sockets."""
import http.client
import json
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
import threading
import unittest
from urllib.parse import urljoin, urlsplit

from test_engine import Store, Fake
from test_nodal import key
from access import panel_path
from server import make_server, PanelServer, FeedServer


class BasePath(unittest.TestCase):
    def test_validation(self):
        self.assertEqual(panel_path(''), '/')
        for value in ('Ab-0_Yzz', '1' * 48):
            self.assertEqual(panel_path(value), '/' + value + '/')
        for value in ('/', '/validPath', 'validPath/', 'valid/path', 'abc1234', 'z' * 49,
                      'space here', 'linefeed\n', 'bad%2Fpath', 'dot.dot.', 'café1234'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                panel_path(value)

    def serve(self, listener):
        self.addCleanup(listener.server_close)
        threading.Thread(target=listener.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(listener.shutdown)
        return listener

    def test_https_prefix(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cert = root / 'fullchain.pem'
        subprocess.run(['openssl', 'req', '-new', '-x509', '-newkey', 'rsa:2048', '-nodes',
                        '-days', '1', '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost',
                        '-keyout', str(root / 'privkey.pem'), '-out', str(cert)], check=True, capture_output=True)
        context = ssl.create_default_context(cafile=str(cert))
        with socket.socket() as a, socket.socket() as b:
            a.bind(('127.0.0.1', 0))
            b.bind(('127.0.0.1', 0))
            panel_port, feed_port = a.getsockname()[1], b.getsockname()[1]
        store = Store(root, Fake(), 'clients.test', root, sub_port=feed_port, panel_port=panel_port)
        local = self.serve(make_server(key(), store, 0))
        slug = 'Admin_4-Node'
        prefix = '/' + slug + '/'
        panel = self.serve(PanelServer(local, 'panel.test', '127.0.0.1', root, '127.0.0.1', base_path=slug))
        feed = self.serve(FeedServer(store))
        origin = 'https://' + panel.authority

        def request(path, status=200, *, server=panel, body=None, token='', headers=None):
            port = server.server_port
            if server is local:
                conn = http.client.HTTPConnection('127.0.0.1', port, timeout=4)
            else:
                conn = http.client.HTTPSConnection('localhost', port, context=context, timeout=4)
            fields = {'Host': panel.authority, 'Origin': origin} if server is panel else {}
            if token:
                fields['Authorization'] = 'Bearer ' + token
            if body is not None:
                fields['Content-Type'] = 'application/json'
            fields.update(headers or {})
            try:
                conn.request('POST' if body is not None else 'GET', path,
                             json.dumps(body) if body is not None else None, fields)
                res = conn.getresponse()
                content = res.read()
                self.assertEqual(res.status, status, path)
                self.assertIn('no-store', res.getheader('Cache-Control'))
                self.assertEqual(res.getheader('Location'), prefix if status == 308 else None)
                return content
            finally:
                conn.close()

        for path in ('/', '/style.css', '/app.js', '/api/status', prefix.lower(),
                     '/' + slug + 'Extra/', '/' + prefix, '/' + slug + '%2F'):
            request(path, 404)
        request(prefix[:-1], 308)
        request(prefix[:-1], 404, body={})
        request(prefix[:-1], 403, headers={'Host': 'other.test'})
        html = request(prefix)
        self.assertIn(b'href="style.css"', html)
        self.assertIn(b'src="app.js"', html)
        for name in ('style.css', 'app.js'):
            resource = urlsplit(urljoin(origin + prefix, name)).path
            self.assertEqual(request(resource), request('/' + name, server=local))
        self.assertIn(b"fetch('api/'", request(prefix + 'app.js'))
        self.assertEqual(request('/', server=local), html)
        request(prefix + 'api/status', 401)
        pin = {'pin': '064928'}
        request('/api/unlock', 404, body=pin)
        request(prefix + 'api/unlock', 404, server=local, body=pin)
        for bad in ({'Host': 'other.test'}, {'Origin': 'https://other.test'},
                    {'Origin': origin + prefix}, {'Sec-Fetch-Site': 'cross-site'}):
            request(prefix + 'api/unlock', 403, body=pin, headers=bad)
        token = json.loads(request(prefix + 'api/unlock', body=pin))['token']
        request('/api/status', 404, token=token)
        request(prefix, 404, server=local, token=token)
        request(prefix + 'api/status', 403, token=token, headers={'Origin': 'null'})
        for server, base in ((panel, prefix), (local, '/')):
            status = json.loads(request(base + 'api/status', server=server, token=token))
            self.assertEqual(status['panel'], origin + prefix)
            self.assertEqual(status['secure'], server is panel)
        revision = json.loads(request(prefix + 'api/inbounds', token=token))['revision']
        create = dict(action='quick-create', name='Device', revision=revision, confirmed=True)
        request('/api/manage', 404, body=create, token=token)
        request(prefix + 'api/manage', 403, body=create, token=token, headers={'Origin': 'null'})
        result = json.loads(request(prefix + 'api/manage', body=create, token=token))
        self.assertEqual(result['revision'], revision + 1)
        share = dict(action='share', revision=result['revision'], id=result['id'],
                     client=result['client'], subscription=True)
        link = json.loads(request(prefix + 'api/manage', body=share, token=token))['link']
        route = urlsplit(link).path
        self.assertTrue(route.startswith('/s/'))
        self.assertTrue(request(route, server=feed))
        request(prefix[:-1] + route, 404, server=feed)
        request(prefix, 404, server=feed)
        request(prefix + 'api/lock', token=token, body={})
        request('/api/status', 401, server=local, token=token)
