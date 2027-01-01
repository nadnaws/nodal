"""TCP_INFO fixtures and a real, unprivileged Linux loopback measurement."""
import json
import os
import socket
import struct
import sys
import unittest
from unittest.mock import patch

import quality


def row(name='entry', port=8443, network='tcp', active=True, listen='127.0.0.1'):
    return dict(id=name, port=port, network=network, active=active, listen=listen)


def frame(payload, seq=1, kind=20, flags=2):
    return struct.pack('=IHHII', 16 + len(payload), kind, flags, seq, 1000) + payload


def done(seq=1):
    return frame(bytes(4), seq, 3)


def connection(port=8443, local='127.0.0.1', uid=4200, state=1, ca=0,
               lost=0, retrans=0, rtt=1200, cwnd=10, total=0):
    v6 = ':' in local
    family = socket.AF_INET6 if v6 else socket.AF_INET
    header = bytearray(72)
    header[0:2] = bytes([family, state])
    struct.pack_into('!HH', header, 4, port, 51937)
    header[8:24 if v6 else 12] = socket.inet_pton(family, local)
    header[24:28] = socket.inet_aton('203.0.113.78')
    struct.pack_into('=I', header, 64, uid)
    info = bytearray(232)
    info[0:2] = bytes([state, ca])
    for offset, value in [(32, lost), (36, retrans), (68, rtt), (80, cwnd), (100, total)]:
        struct.pack_into('=I', info, offset, value)
    attrs = struct.pack('=HHB3xHH', 5, 8, 0, len(info) + 4, 2) + info
    return frame(header + attrs, 2 if v6 else 1)


class QualityTests(unittest.TestCase):
    def collect(self, rows, *packets):
        with patch.object(sys, 'platform', 'linux'), \
             patch.object(os, 'geteuid', return_value=4200), \
             patch.object(socket, 'AF_NETLINK', 16, create=True), \
             patch.object(socket, 'socket') as make_socket:
            self.channel = make_socket.return_value.__enter__.return_value
            self.channel.recvmsg.side_effect = [(pkt, [], 0, (0, 0)) if isinstance(pkt, bytes)
                                                else pkt for pkt in packets]
            return quality.snapshot(rows)

    def test_aggregate_by_active_bind_port_and_uid_without_peer_data(self):
        rows = [row(), row('web', 9400, 'ws', listen='0.0.0.0'), row('empty', 443, 'grpc')]
        v4 = (connection(total=6) + connection(rtt=2400, cwnd=20, total=4, ca=3) +
              connection(uid=0) + connection(state=10) + connection(local='127.0.0.2') +
              connection(port=53000) + connection(port=9400, rtt=0, lost=1))
        v6 = connection(local='::ffff:127.0.0.1', retrans=1, total=2, rtt=0)
        v6 += connection(port=9400, local='2001:db8::1', ca=2, rtt=10483)
        sample = self.collect(rows, v4, done(), v6 + done(2))
        self.assertEqual(set(sample), {'items', 'sampled'})
        self.assertGreater(sample['sampled'], 10**12)
        self.assertEqual(sample['items'], {
            'entry': dict(status='ok', connections=3, rttMs=1.8, cwnd=13.3, retransmissions=12, congested=2),
            'web': dict(status='ok', connections=2, rttMs=10.483, cwnd=10, retransmissions=0, congested=2),
            'empty': dict(status='idle', connections=0, rttMs=None, cwnd=None, retransmissions=None, congested=None),
        })
        for value in ('203.0.113.78', '51937', '127.0.0.1', '2001:db8::1'):
            self.assertNotIn(value, json.dumps(sample))
        self.assertEqual(len(self.channel.sendto.call_args_list), 2)
        for call, family in zip(self.channel.sendto.call_args_list, [socket.AF_INET, socket.AF_INET6]):
            request, destination = call.args
            self.assertEqual(destination, (0, 0))
            self.assertEqual(struct.unpack_from('=IHH', request), (72, 20, 0x301))
            self.assertEqual(struct.unpack_from('=BBBBI', request, 16), (family, 6, 2, 0, 2))

    def test_current_signals_are_distinct_from_historical_retransmissions(self):
        packets = connection(total=20, ca=1, rtt=0) + connection(ca=4, rtt=0)
        result = self.collect([row(network='xhttp')], packets + done(), done(2))['items']['entry']
        self.assertEqual(result['congested'], 1)
        self.assertEqual(result['retransmissions'], 20)
        self.assertIsNone(result['rttMs'])

    def test_inactive_and_unsupported_do_not_open_socket(self):
        rows = [row(active=False), row('udp', 8444, 'kcp'), row('quic', 8445, 'hysteria')]
        with patch.object(socket, 'socket') as make_socket:
            self.assertEqual(quality.snapshot([])['items'], {})
            items = quality.snapshot(rows)['items']
            make_socket.assert_not_called()
        self.assertEqual(items['entry']['status'], 'inactive')
        for key in ('udp', 'quic'):
            self.assertEqual(items[key]['status'], 'unsupported')
            self.assertIsNone(items[key]['connections'])
        with patch.object(sys, 'platform', 'darwin'):
            self.assertEqual(quality.snapshot([row()])['items']['entry']['status'], 'unavailable')

    def test_fail_closed_on_incomplete_or_invalid_dumps(self):
        bad_info = connection()[:96]
        for failure in (PermissionError('203.0.113.78'), TimeoutError(), b'', b'short',
                        frame(bytes(4), kind=2), frame(bytes(4), kind=3, flags=16),
                        frame(struct.pack('=i', -1), kind=3), frame(bad_info[16:]),
                        (done(), [], socket.MSG_TRUNC, (0, 0)), (done(), [], 0, (1000, 0)),
                        done(2)):
            with self.subTest(failure=failure):
                sample = self.collect([row()], connection(), failure)
                self.assertNotIn('203.0.113.78', json.dumps(sample))
                self.assertEqual(sample['items']['entry'], dict(status='unavailable', connections=None,
                                 rttMs=None, cwnd=None, retransmissions=None, congested=None))
        for limit, value in [('_MAX_BYTES', 1), ('_TIMEOUT', 0)]:
            with patch.object(quality, limit, value):
                sample = self.collect([row()], done(), done(2))
                self.assertEqual(sample['items']['entry']['status'], 'unavailable')

    @unittest.skipUnless(sys.platform == 'linux', 'Linux SOCK_DIAG only')
    def test_established_loopback_for_current_uid(self):
        with socket.socket() as listener:
            listener.settimeout(2)
            listener.bind(('127.0.0.1', 0))
            listener.listen()
            address = listener.getsockname()
            rows = [row(port=address[1], network='httpupgrade')]
            with socket.create_connection(address, timeout=2) as client, listener.accept()[0] as peer:
                peer.settimeout(2)
                peer.sendall(b'a')
                self.assertEqual(client.recv(1), b'a')
                client.sendall(b'b')
                self.assertEqual(peer.recv(1), b'b')
                result = quality.snapshot(rows)['items']['entry']
                self.assertEqual(result['status'], 'ok')
                self.assertEqual(result['connections'], 1)
                self.assertGreater(result['rttMs'], 0)
                self.assertGreater(result['cwnd'], 0)
                self.assertGreaterEqual(result['retransmissions'], 0)
                self.assertIn(result['congested'], (0, 1))
            self.assertEqual(quality.snapshot(rows)['items']['entry']['status'], 'idle')
