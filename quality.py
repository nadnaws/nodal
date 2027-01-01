"""Live per-listener TCP measurements, using unprivileged Linux SOCK_DIAG."""
from dataclasses import dataclass
import os
import socket
import struct
import sys
import time


# Linux UAPI: netlink.h, sock_diag.h, inet_diag.h and tcp.h. Netlink fields
# are native endian except the network-order addresses and ports.
_NETLINK_SOCK_DIAG = 4
_SOCK_DIAG_BY_FAMILY = 20
_INET_DIAG_INFO = 2
_TCP_ESTABLISHED = 1
_REQUEST_DUMP = 0x301
_DUMP_INTR = 0x10
_NLMSG_DONE = 3
_HEADER = struct.Struct('=IHHII')
_MAX_BYTES = 16 * 1024 * 1024
_TIMEOUT = 0.5
_MAPPED = bytes(10) + b'\xff\xff'


def _remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


def _messages():
    """Stream established sockets. Never expose partial or interrupted dumps."""
    deadline = time.monotonic() + _TIMEOUT
    remaining = _MAX_BYTES
    with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, _NETLINK_SOCK_DIAG) as channel:
        for seq, family in enumerate((socket.AF_INET, socket.AF_INET6), 1):
            # inet_diag_req_v2 requests TCP_INFO only, with an empty sockid.
            request = struct.pack('=BBBxI48x', family, socket.IPPROTO_TCP,
                                  1 << (_INET_DIAG_INFO - 1), 1 << _TCP_ESTABLISHED)
            header = _HEADER.pack(_HEADER.size + len(request), _SOCK_DIAG_BY_FAMILY,
                                  _REQUEST_DUMP, seq, 0)
            channel.settimeout(_remaining(deadline))
            channel.sendto(header + request, (0, 0))
            done = False
            while not done:
                channel.settimeout(_remaining(deadline))
                packet, _, flags, sender = channel.recvmsg(65536)
                remaining -= len(packet)
                if not packet or remaining < 0 or flags & socket.MSG_TRUNC or sender != (0, 0):
                    raise OSError
                data = memoryview(packet)
                while data:
                    size, kind, flags, number, _ = _HEADER.unpack_from(data)
                    if not _HEADER.size <= size <= len(data) or number != seq or flags & _DUMP_INTR:
                        raise OSError
                    body = data[_HEADER.size:size]
                    data = data[(size + 3) & ~3:]
                    if kind == _NLMSG_DONE:
                        if data or (body and struct.unpack_from('=i', body)[0]):
                            raise OSError
                        done = True
                    elif kind == _SOCK_DIAG_BY_FAMILY and len(body) >= 72 and body[0] == family:
                        if body[1] == _TCP_ESTABLISHED:
                            yield body
                    else:  # Includes NLMSG_ERROR and NLMSG_OVERRUN.
                        raise OSError
    _remaining(deadline)


def _info(message):
    # Attributes following struct inet_diag_msg have 4-byte alignment.
    data = message[72:]
    while data:
        size, kind = struct.unpack_from('=HH', data)
        if not 4 <= size <= len(data):
            raise OSError
        if kind == _INET_DIAG_INFO:
            # Read only the stable prefix of struct tcp_info through
            # tcpi_total_retrans. Newer kernels append additional fields.
            return struct.unpack_from('=xB30xII28xI8xI16xI', data[4:size])
        data = data[(size + 3) & ~3:]
    raise OSError


def _empty(status):
    return dict(status=status, connections=0 if status == 'idle' else None,
                rttMs=None, retransmissions=None, congested=None, cwnd=None)


@dataclass
class _Totals:
    identifier: str
    local: bytes
    count: int = 0
    timed: int = 0
    rtt_us: int = 0
    retransmissions: int = 0
    congested: int = 0
    cwnd: int = 0

    def add(self, message):
        # Go may use a dual-stack listener for a wildcard IPv4 bind.
        local = message[8:12] if message[0] == socket.AF_INET else message[8:24]
        if self.local and local != self.local and local != _MAPPED + self.local:
            return
        ca, lost, retrans, rtt, cwnd, total = _info(message)
        self.count += 1
        self.timed += bool(rtt)  # No RTT estimate before a sample is available.
        self.rtt_us += rtt
        self.retransmissions += total
        self.cwnd += cwnd
        # CWR, Recovery and Loss reflect current pressure. Historical
        # retransmissions alone do not mark a connection as congested.
        self.congested += bool(lost or retrans or ca in (2, 3, 4))

    def result(self):
        if not self.count:
            return _empty('idle')
        return dict(status='ok', connections=self.count,
                    rttMs=round(self.rtt_us / self.timed / 1000, 3) if self.timed else None,
                    retransmissions=self.retransmissions, congested=self.congested,
                    cwnd=round(self.cwnd / self.count, 1))


def snapshot(rows):
    """Aggregate by unique inbound port, bind address and Nodal's effective UID.

    Take validated listener metadata only. Never decode peer fields or retain
    individual socket records, errors, client data or history.
    """
    items = {}
    ports = {}
    for row in rows:
        if not row['active']:
            status = 'inactive'
        elif row['network'] not in ('tcp', 'ws', 'httpupgrade', 'grpc', 'xhttp'):
            status = 'unsupported'
        else:
            status = 'unavailable'
            bind = row['listen']
            local = b'' if bind in ('', '0.0.0.0') else socket.inet_pton(socket.AF_INET, bind)
            ports[row['port']] = _Totals(row['id'], local)
        items[row['id']] = _empty(status)
    if ports and sys.platform == 'linux' and hasattr(socket, 'AF_NETLINK'):
        uid = os.geteuid()
        try:
            for message in _messages():
                target = ports.get(struct.unpack_from('!H', message, 4)[0])
                if target and struct.unpack_from('=I', message, 64)[0] == uid:
                    target.add(message)
        except (OSError, struct.error):
            pass  # Suppress kernel errors and discard inconsistent samples.
        else:
            items.update((t.identifier, t.result()) for t in ports.values())
    return dict(sampled=int(time.time() * 1000), items=items)
