"""Shared, bounded live counters for authenticated panels. No per-session data."""
import threading
import time

import quality
from engine import now_ms

# Exactly the mutable readings that can change between configuration revisions.
FIELDS=('up','down','totalUp','totalDown','lastOnline','firstUsed','expiry','nextReset')


class Dashboard:
    def __init__(self,store):
        self.store=store
        self.revision=None
        self.cursor=0
        self.previous={}
        self.quality_lock=threading.Lock()
        self.cached=None
        self.expires=0
        self.listeners=None

    def _quality(self,listeners):
        # Never hold the accounting lock while reading kernel statistics.
        with self.quality_lock:
            if self.listeners!=listeners or time.monotonic()>=self.expires:
                try:
                    self.cached=quality.snapshot(listeners)
                except (OSError,ValueError,TimeoutError):
                    self.cached={'sampled':int(time.time()*1000),'items':{}}
                self.listeners=listeners
                self.expires=time.monotonic()+5
            return self.cached

    def _listener(self,record,running,status):
        return dict(id=record['id'],port=record['port'],network=record['network'],
                    listen=record.get('listen') or self.store.core.listen,
                    active=bool(running and status=='Active'))

    def quality(self):
        with self.store.lock:
            running=self.store.core.running()
            rows=[self._listener(record,running,status)
                  for _,j,record,status,_ in self.store.readings(now_ms(),running) if j<0]
        return self._quality(rows)

    def read(self,revision=None,cursor=None):
        store=self.store
        with store.lock:
            version=store.data['revision']
            if version!=self.revision:
                self.previous.clear()
                self.revision=version
            full=revision!=version or not cursor or cursor>self.cursor
            result=store.view() if full else None
            now=now_ms()
            running=result['running'] if full else store.core.running()
            self.cursor+=1
            updates=[]
            listeners=[]
            if full:
                def readings():
                    for i,row in enumerate(result['items']):
                        for j,user in enumerate(row['clients']):
                            yield i,j,user,user['status'],user['online']
                        yield i,-1,row,row['status'],row['online']
                records=readings()
            else:
                records=store.readings(now,running)
            for i,j,record,status,online in records:
                if j<0:
                    listeners.append(self._listener(record,running,status))
                values=tuple(record[k] for k in FIELDS)+(status,online)
                last=self.previous.get((i,j))
                if last is None or last[0]!=values:
                    self.previous[i,j]=last=(values,self.cursor)
                if not full and last[1]>cursor:
                    updates.append((i,j,*values))
            if not full:
                result=dict(revision=version,timestamp=now//1000,running=running,
                            warning=store.warning,updates=updates)
            result['cursor']=self.cursor
        result['quality']=self._quality(listeners)
        return result
