"""Short-lived, health-checked Xray balancer overrides on the private socket."""
import math
import os
import secrets
import subprocess
import threading
import time

from routing import STICKY_COOLDOWN, STICKY_MARGIN_MS

OVERRIDE = '/xray.app.router.command.RoutingService/OverrideBalancerTarget'
WATCHDOG = 15  # Three missed five-second monitor cycles.


def _pools(store):
    return [p for p in store.data.get('routing', {}).get('balancers', [])
            if p.get('strategy') == 'sticky']


def _choose(pool, pin, healthy):
    candidates = [tag for tag in pool['selector'] if tag in healthy]
    if not candidates:
        return ''
    best = min(candidates, key=healthy.get)
    if pin and pin[0] in candidates:
        current, since = pin
        gain = healthy[current] - healthy[best]
        if (time.monotonic() - since < pool.get('cooldown', STICKY_COOLDOWN)
                or gain <= 0 or gain < pool.get('marginMs', STICKY_MARGIN_MS)):
            return current
    return best


def _override(path, group, target):
    from diagnostics import _field, _rpc
    try:
        _rpc(path, OVERRIDE, _field(1, group) + _field(2, target))
    finally:
        path.unlink(missing_ok=True)


class StickyRouter:
    """Serialize writes and lease expiry. Views only take the short store lock."""
    def __init__(self):
        self._writer = threading.Lock()
        self._child = None
        self._pins = {}
        self._timer = None

    def view(self, store):
        with store.lock:
            active = store.core.child is self._child and store.core.running()
            now = time.monotonic()
            rows = []
            for pool in _pools(store):
                pin = self._pins.get(pool['tag']) if active else None
                remaining = pool.get('cooldown', STICKY_COOLDOWN) - (now - pin[1]) if pin else 0
                rows.append(dict(tag=pool['tag'], selected=pin[0] if pin else '',
                                 cooldownRemaining=max(0, math.ceil(remaining))))
            return rows

    def update(self, store, child, config, events):
        with self._writer:
            self._sync(store, child, config, events)

    def _expire(self, store, child):
        with self._writer:
            # cancel() can race a callback already waiting on the writer.
            if self._timer is not threading.current_thread():
                return
            with store.lock:
                config = store.core.applied
            self._sync(store, child, config, None)

    def _sync(self, store, child, config, events):
        core = store.core
        with store.lock:
            if core.child is not child or core.applied is not config or not core.running():
                return
            if self._child is not child:
                self._child = child
                self._pins.clear()
            pools = _pools(store)
            # Xray returns cached observations. Repeated reads must never
            # extend the lifetime of a probe that has stopped updating.
            ttl = 2 * store.data.get('routing', {}).get('probeInterval', 60) + 10
        for pool in pools:
            group = pool['tag']
            with store.lock:
                if core.child is not child or core.applied is not config or not core.running():
                    break
                now = time.time()
                healthy = {tag: ms for tag, stamp, alive, ms in events or ()
                           if alive and ms is not None and 0 <= now - stamp < ttl}
                pin = self._pins.get(group)
                target = _choose(pool, pin, healthy)
                if (pin and pin[0] == target) or (not target and group not in self._pins):
                    continue
                # Hold a name for this socket inode while the lock is released.
                # A replacement child may already be using the canonical name
                # by the time curl connects. Keep within the same sun_path limit.
                alias = core.socket_path.with_name('.' + secrets.token_hex(4))
                try:
                    os.link(core.socket_path, alias)
                except OSError:
                    continue
            applied = False
            try:
                _override(alias, group, target)
                applied = True
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
            with store.lock:
                if core.child is not child or not core.running():
                    break
                if not applied or core.applied is not config:
                    # A lost reply or in-place reconfiguration can leave an
                    # unconfirmed override. Retry even a clear on the next pass.
                    self._pins[group] = None
                elif target:
                    self._pins[group] = (target, time.monotonic())
                else:
                    self._pins.pop(group, None)

        if self._timer:
            self._timer.cancel()
            self._timer = None
        if self._pins:
            self._timer = threading.Timer(WATCHDOG, self._expire, args=(store, child))
            self._timer.daemon = True
            self._timer.start()
