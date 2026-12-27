"""Read Linux counters without shelling out or collecting command lines."""
from pathlib import Path
from collections import deque
from threading import Lock
import time
import shutil
import os

def text(path):
    return path.read_text(encoding="utf-8",errors="replace")

def processes(proc,managed=None):
    found={}
    for pid in proc.iterdir():
        if not pid.name.isdecimal():
            continue
        try:
            name=text(pid/'comm').strip().lower()
            role='nodal' if int(pid.name)==os.getpid() else 'xray' if (managed is None or int(pid.name)==managed) and (name=='xray' or name.startswith('xray-')) else None
            if not role:
                continue
            rss=next((int(l.split()[1])*1024 for l in text(pid/'status').splitlines() if l.startswith('VmRSS:')),None)
            stat=text(pid/'stat').rsplit(')',1)[1].split()
            if stat[0] not in ('X','Z'):
                found[role]={'rss':rss,'started':int(stat[19])/os.sysconf('SC_CLK_TCK')}
        except (OSError,IndexError,ValueError):
            continue
    return found

def counters(proc):
    rows=text(proc/'stat').splitlines()
    fields=list(map(int,rows[0].split()[1:9]))
    total=sum(fields)
    active=total-fields[3]-fields[4]
    n=sum(1 for r in rows if r.startswith('cpu') and r[3].isdigit())
    ram={}
    for row in text(proc/'meminfo').splitlines():
        key,_,rest=row.partition(':')
        if key in ('MemTotal','MemAvailable','SwapTotal','SwapFree'):
            ram[key]=int(rest.split()[0])*1024
    interfaces={}
    for row in text(proc/'net/dev').splitlines()[2:]:
        iface,_,rest=row.partition(':')
        if iface.strip()!='lo':
            v=rest.split()
            interfaces[iface.strip()]=(int(v[0]),int(v[8]))
    return total,active,n,ram,interfaces

class Monitor:
    def __init__(self,proc=Path('/proc')):
        self.proc=proc
        self.previous=None
        self.history=deque(maxlen=3601)
        self.lock=Lock()
        self.data=None
        self.processes={}
        self.managed=None
        self.last_scan=-60

    def sample(self):
        try:
            self._collect()
        except (OSError,ValueError,KeyError,IndexError):
            with self.lock:
                self.data=None

    def _collect(self):
        now=time.monotonic()
        total,busy,n,m,interfaces=counters(self.proc)
        boot=float(text(self.proc/'uptime').split()[0])
        sockets={'tcp':0,'udp':0}
        for proto in sockets:
            for suffix in ('','6'):
                try:
                    with (self.proc/'net'/(proto+suffix)).open() as stream:
                        next(stream,None)
                        sockets[proto]+=sum(1 for _ in stream)
                except OSError:
                    pass
        try:
            threads=len(list((self.proc/'self/task').iterdir()))
        except OSError:
            threads=None
        disk=shutil.disk_usage('/')
        if now-self.last_scan>=15:
            self.processes=processes(self.proc,self.managed)
            self.last_scan=now
        services={k:dict(rss=v['rss'],uptime=int(max(0,boot-v['started']))) for k,v in self.processes.items()}
        cpu=None
        with self.lock:
            if self.previous:
                prev,oldtotal,oldbusy,oldnet=self.previous
                dt=now-prev
                if dt>0 and total>oldtotal:
                    cpu=round(max(0,min(100,100*(busy-oldbusy)/(total-oldtotal))),1)
                    rates=[round(sum(max(0,v[j]-oldnet[k][j]) for k,v in interfaces.items() if k in oldnet)/dt/1024,2) for j in (0,1)]
                    if dt>15:
                        self.history.clear()
                    self.history.append([int(time.time()),*rates,cpu])
            self.previous=(now,total,busy,interfaces)
            self.data=dict(load=list(os.getloadavg()),threads=threads,kernel=os.uname().release,**sockets,
                received=sum(v[0] for v in interfaces.values()),sent=sum(v[1] for v in interfaces.values()),
                cpu=cpu,cores=n,uptime=int(boot),services=services,
                memory=[m['MemTotal']-m['MemAvailable'],m['MemTotal']],
                disk=[disk.used,disk.total],swap=[m['SwapTotal']-m['SwapFree'],m['SwapTotal']],
                traffic=sum(sum(v) for v in interfaces.values()),sampled=int(time.time()))
    def snapshot(self):
        with self.lock:
            if self.data is None:
                return None
            return dict(self.data,history=list(self.history))
