"""Exercise the stock admission rate with 1,000 loopback streams and no Internet traffic."""
import asyncio
from pathlib import Path
import resource
import sys
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import warp
from warp_guard import WarpGuard

CONNECT = b'\x05\x01\x00\x01\x7f\x00\x00\x01\x01\xbb'
OK = b'\x05\x00\x00\x01'+bytes(6)


async def echo(reader,writer):
    try:
        assert await reader.readexactly(3)==b'\x05\x01\x00'
        writer.write(b'\x05\x00')
        if not await reader.read(1):  # Health probe
            return
        assert await reader.readexactly(9)==CONNECT[1:]
        writer.write(OK)
        while data:=await reader.read(256):
            writer.write(data)
            await writer.drain()
    finally:
        writer.close()


async def exercise(guard):
    password=guard.endpoint()['users'][0]['pass'].encode()
    auth=b'\x01\x05nodal'+bytes([len(password)])+password
    clients=[]

    async def connect():
        r,w=await asyncio.open_connection(warp.HOST,guard.port)
        w.write(b'\x05\x01\x02'+auth+CONNECT)
        assert await r.readexactly(14)==b'\x05\x02\x01\x00'+OK,guard.snapshot()
        clients.append((r,w))

    async def exchange(index,r,w):
        msg=index.to_bytes(4,'big')
        w.write(msg)
        assert await r.readexactly(4)==msg

    try:
        for offset in range(0,1000,24):
            await asyncio.gather(*(connect() for _ in range(min(24,1000-offset))))
        stats=guard.snapshot()
        assert stats['active']==stats['effectiveLimit']==stats['peak']==1000,stats
        assert stats['rejected']==stats['disconnects']==0,stats
        extra=asyncio.create_task(connect())
        await asyncio.sleep(.15)
        assert guard.snapshot()['queued']==1 and not extra.done()
        clients.pop()[1].close()
        await asyncio.wait_for(extra,3)
        await asyncio.gather(*(exchange(i,r,w) for i,(r,w) in enumerate(clients)))
        stats=guard.snapshot()
        assert stats['active']==stats['peak']==1000 and stats['rejected']==0,stats
        print('PASS: 1,000 concurrent loopback echoes and queued replacement',stats)
    finally:
        for _,writer in clients:
            writer.close()


async def main():
    # Both ends of each relay live in this one process.
    soft,hard=resource.getrlimit(resource.RLIMIT_NOFILE)
    if soft!=resource.RLIM_INFINITY and soft<8192:
        resource.setrlimit(resource.RLIMIT_NOFILE,(8192,hard))
    async with await asyncio.start_server(echo,warp.HOST,0) as proxy:
        with patch.object(warp,'PORT',proxy.sockets[0].getsockname()[1]):
            guard=WarpGuard(dict(limit=32,burstLimit=1000,privacy=True,recovery=True))
            try:
                await asyncio.wait_for(exercise(guard),125)
            finally:
                guard.close()


if __name__=='__main__':
    asyncio.run(main())
