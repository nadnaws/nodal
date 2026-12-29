"""Keyboard picker for Nodal. Only navigation runs in the alternate screen."""
import os
import re
import select
import socket
import sys
import termios
import tty
from pathlib import Path

GROUPS = (
    ('Service', (15, 16, 11, 12, 13, 14, 17, 18)),
    ('Panel', (10, 6, 7, 8, 9)),
    ('Certificates', (19, 20)),
    ('Network', (21, 22, 23)),
    ('System tools', (24, 25, 26)),
    ('Installation', (1, 2, 3, 4, 5)),
)

ACTIONS = [
    ('Exit', 'Return to the shell.'),
    ('Install / guided setup', 'Resume setup for HTTPS, client TLS and your first VLESS profile.'),
    ('Update Nodal', 'Back up and apply a verified local package. The service will restart.'),
    ('Update menu', 'The menu ships with Nodal. This updates the whole package.'),
    ('Legacy version', 'Review a compatible older build before rolling back.'),
    ('Uninstall', 'Keep your data for later, or permanently erase Nodal and its backups.'),
    ('Reset PIN', 'Replace the six-digit console PIN and end existing sessions.'),
    ('Change web base path', 'Generate a private path or restore the root path.'),
    ('Reset settings', 'Reset panel access or restore a saved backup.'),
    ('Change panel port', 'Move the HTTPS panel to another port. Client ports stay unchanged.'),
    ('Settings & backups', 'Inspect access settings, diagnostics, subscriptions and backups.'),
    ('Start Nodal', 'Start the panel and its managed traffic engine.'),
    ('Stop Nodal', 'Stop the panel and Xray. Connected clients will disconnect.'),
    ('Restart Nodal', 'Restart the service. Sessions end and traffic may pause briefly.'),
    ('Restart Xray', 'Restart just the traffic engine. The panel stays online.'),
    ('Service status', 'Inspect the panel, Xray, ports and access settings.'),
    ('Service logs', 'Read recent service events from the system journal.'),
    ('Enable autostart', 'Start Nodal automatically when the server boots.'),
    ('Disable autostart', 'Keep the current session running but disable startup on boot.'),
    ('TLS certificates', 'Set up, inspect or renew certificates for the panel and clients.'),
    ('Cloudflare DNS', 'Use a DNS challenge for a panel or client certificate.'),
    ('Panel IP access', 'Choose who can reach the HTTPS login. The PIN is still required.'),
    ('Firewall rules', 'Manage Nodal TCP rules in an active UFW firewall.'),
    ('SSH port forwarding', 'Prepare an SSH tunnel command for private panel access.'),
    ('BBR congestion control', 'Try BBR until reboot or restore the previous network settings.'),
    ('Geo files', 'Check GeoIP and GeoSite data, update now or schedule daily updates.'),
    ('Ookla speed test', 'Measure throughput using the Ookla CLI when installed.'),
]

HELP = {
    'Set up HTTPS panel': 'Choose a domain and certificate source for the PIN screen.',
    'Set up client TLS': 'Reuse the panel certificate or configure a separate domain.',
    'View certificates': 'Check domain names, certificate source and remaining validity.',
    'Renew certificates': 'Request renewal of managed certificates that are due.',
    'Disable HTTPS': 'The panel will remain available through private SSH access.',
    'Create backup': 'Save the PIN verifier, client records, settings and private keys.',
    'Restore backup': 'Replace current settings, PIN, TLS keys and client records.',
    'Purge all Nodal data': 'Permanent removal includes clients, local backups, PIN and keys.',
    'Uninstall and retain data': 'Remove the application and service. Keep the account and data.',
    'Trusted addresses only': 'Choose trusted IPv4 addresses or networks for the PIN screen.',
    'Any IPv4 address': 'Anyone who reaches the HTTPS port can try the PIN.',
    'Guided setup': 'Review the domain, certificate method and first client.',
    'Database status': 'Show the daily schedule, last check and installed file checksums.',
    'Update both now': 'Fetch both V2Fly databases and test your routes before applying.',
    'Enable daily updates': 'Schedule daily checks for new GeoIP and GeoSite releases.',
    'Disable daily updates': 'Keep both databases and stop checking for updates.',
    'Install database': 'Install a local .dat file with its published SHA-256.',
    'Remove database': 'Delete an unused database. Daily updates can reinstall it.',
    'Cloudflare check': 'Check panel DNS, TLS and Cloudflare headers without signing in.',
}
HELP = {label.lower(): hint for label, hint in HELP.items()}
ALIASES = {
    1: 'setup install', 10: 'backup restore settings subscription diagnostics doctor cloudflare check',
    14: 'engine', 15: 'health check', 16: 'journal', 19: 'ssl tls https certbot domain renew',
    20: 'dns ssl tls domain certificate', 21: 'allowlist limit ipv4', 22: 'ufw',
    23: 'tunnel', 25: 'geosite geoip daily updates', 26: 'speedtest',
}
LOGO = ['                  ██        ██', '█▄▄▄▄   ▄▄▄▄   ▄▄▄██  ▄▄▄▄  ██', '██  ██ ██  ██ ██  ██  ▄▄▄██ ██', '██  ██ ▀████▀ ▀█████ ▀██▀██ ██']

COLORS = dict(ink='f3f1ef', muted='a6a4ae', dim='94929d', rule='393842',
              coral='ff786d', mint='75dbb0', sand='f4ca92', hot='1b1113', bg='111115')
ARROWS = {b'A': 'up', b'B': 'down', b'C': 'right', b'D': 'left'}


class Back(Exception):
    """Return to the dashboard before entering an action."""


def supported():
    return (sys.stdin.isatty() and sys.stdout.isatty()
            and os.getenv('TERM', '') not in ('', 'dumb')
            and (sys.stdout.encoding or '').lower() in ('utf-8', 'utf8')
            and os.isatty(sys.stdin.fileno())
            and all(os.get_terminal_size(sys.stdout.fileno())))


def keypress(fd):
    key = os.read(fd, 1)
    if key in (b'', b'\x03', b'\x04'):
        raise EOFError
    if key == b'\x1b':
        for prefix in (True, False):
            if not select.select([fd], [], [], .08)[0]:
                return 'esc'
            code = os.read(fd, 1)
            if not prefix:
                return ARROWS.get(code, '')
            if code not in (b'[', b'O'):
                return 'esc'
    if key in (b'\r', b'\n'):
        return 'enter'
    if key in (b'\x08', b'\x7f'):
        return 'backspace'
    return 'right' if key == b'\t' else key.decode('ascii', 'ignore')


def safe(text):
    return re.sub('[^ -~]', '?', str(text))


def machine():
    try:
        for line in Path('/etc/os-release').read_text().splitlines():
            if line.startswith('PRETTY_NAME='):
                return safe(line.split('=', 1)[1].strip('"'))
    except (OSError, ValueError):
        pass
    return 'Linux'


class Screen:
    def __init__(self, width, height):
        self.width, self.height = min(width - 1, 100), min(height, 29)
        self.color = 'NO_COLOR' not in os.environ
        self.parts = ['\033[0m\033[2J']
        if self.color:
            for row in range(self.height):
                self.put(row, 0, ' ' * self.width)

    def put(self, y, x, text, fg='ink', bold=False, selected=False, limit=None):
        space = min(self.width - x, limit if limit is not None else self.width)
        if not (0 <= y < self.height and x >= 0 and space > 0):
            return
        if len(text) > space:
            text = text[:space-1] + '…'
        attrs = ['0', '1' if bold or selected else '22']
        if self.color:
            for code, name in ((38, 'hot' if selected else fg), (48, 'coral' if selected else 'bg')):
                attrs.extend([str(code), '2', *map(str, bytes.fromhex(COLORS[name]))])
        elif selected:
            attrs.append('7')
        self.parts.append(f'\033[{y+1};{x+1}H\033[' + ';'.join(attrs) + 'm' + text)

    def render(self):
        return ''.join(self.parts) + '\033[0m'


class Picker:
    def __init__(self, version, commands):
        self.version = 'v' + version
        self.host = safe(socket.gethostname())
        self.platform = machine()
        self.commands = commands
        self.group = self.index = 0
        self.states = ()

    def rows(self):
        if self.options:
            return self.options
        if self.query is None:
            return [(i, ACTIONS[i][0]) for i in GROUPS[self.group][1]]
        terms = self.query.lower().split()
        return [(i, name) for i, (name, _) in enumerate(ACTIONS) if i and all(
            term in f'{i} {name} {self.commands[i]} {ALIASES.get(i, "")}'.lower() for term in terms)]

    def reset(self, title='', options=()):
        self.title, self.options = title, options
        self.pos = 0 if options else self.index
        self.query = None
        self.number = ''

    def key(self, key):
        rows = self.rows()
        if key == 'esc':
            if self.query is not None or self.number:
                self.reset(self.title, self.options)
            elif self.options:
                raise Back
            else:
                return 0
        elif key == 'enter':
            if self.number:
                num = int(self.number)
                if num == 0:
                    if self.options:
                        raise Back
                    return 0
                if self.options:
                    if num not in dict(rows):
                        return
                elif num >= len(ACTIONS):
                    return
            elif rows:
                num = rows[self.pos][0]
            else:
                return
            if not self.options:
                self.group = next(j for j, (_, nums) in enumerate(GROUPS) if num in nums)
                self.index = GROUPS[self.group][1].index(num)
            return num
        elif key == 'backspace':
            if self.query is not None:
                self.query = self.query[:-1]
                self.pos = 0
            else:
                self.number = self.number[:-1]
        elif key in ('up', 'down') and rows:
            self.pos = (self.pos + (1 if key == 'down' else -1)) % len(rows)
            self.number = ''
        elif key in ('left', 'right') and not self.options:
            self.group = (self.group + (1 if key == 'right' else -1)) % len(GROUPS)
            self.index = 0
            self.reset()
        elif len(key) == 1 and key.isprintable():
            if self.query is not None:
                self.query = (self.query + key)[:48]
                self.pos = 0
            elif key.isdigit():
                if len(self.number) < 6:
                    self.number += key
            elif key in 'qQ':
                if self.options:
                    raise Back
                return 0
            elif not self.options and (key.isalpha() or key == '/'):
                self.number = ''
                self.query = '' if key == '/' else key
                self.pos = 0

    def draw(self, width, height):
        screen = Screen(width, height)
        w, h = screen.width, screen.height
        put = screen.put
        if w < 36 or h < 16:
            put(0, 0, 'nodal_  /  q to exit', 'coral')
            put(2, 0, 'Resize to 37 × 16 or larger.')
            return screen.render()
        wide = w >= 72 and h >= 20
        roomy = wide and h >= 27
        pad = 3 if w >= 80 else 1
        end = w - pad
        y = int(roomy)
        if wide and h >= 24:
            for j, line in enumerate(LOGO):
                put(y+j, pad, line)
            put(y+3, pad+31, '▄▄▄▄', 'coral')
            for j, text in enumerate((self.host, self.platform + '  /  ' + self.version)):
                text = text[:end-pad-36]
                put(y+j+1, end-len(text), text, 'dim' if j else 'ink')
            y += 4 + int(roomy)
        else:
            put(y, pad, 'nodal_', 'coral', True)
            title = self.host[:end-pad-11-len(self.version)] + '  /  ' + self.version
            put(y, end-len(title), title, 'muted')
            y += 1
        if w >= 72:
            for j, (label, value, ok) in enumerate(self.states):
                x = pad + j*(end-pad)//4
                put(y, x, ('+' if ok else '-') if 'NO_COLOR' in os.environ else '●', 'mint' if ok else 'coral')
                put(y, x+2, label, 'muted')
                put(y, x+3+len(label), value, 'ink' if ok else 'coral', True,
                    limit=(end-pad)//4-3-len(label))
        else:
            for j, (name, value, ok) in enumerate(self.states):
                label = ('Boot' if j == 2 else name) + ' ' + value
                if 'NO_COLOR' in os.environ:
                    label = ('+' if ok else '-') + label
                put(y+j//2, pad+j%2*((end-pad)//2), label, 'mint' if ok else 'coral',
                    limit=(end-pad)//2-1)
            y += 1
        y += 1
        put(y, pad, '─'*(end-pad), 'rule')
        y += 2 if roomy else 1
        footer = h - (6 if roomy else 5)
        left = pad
        if wide:
            put(y, pad, 'SECTIONS', 'dim', True)
            for j, (name, _) in enumerate(GROUPS):
                active = j == self.group and self.query is None
                put(y+2+j, pad, ('▸ ' if active else '  ') + name, 'coral' if active else 'muted', active)
            if y+9 < footer:
                put(y+9, pad+2, '0  Exit', 'dim')
            for line in range(y, footer):
                put(line, pad+22, '│', 'rule')
            left += 25
        size = end - left
        rows = self.rows()
        start = y + (2 if h >= 22 else 1)
        page = footer - start
        offset = max(0, self.pos - page + 1)
        search = self.query is not None
        header = self.title or ('Search all commands' if search else 'Commands' if wide else GROUPS[self.group][0])
        count = f'{self.group+1:02} / {len(GROUPS):02}' if not self.options else ''
        if search:
            count = f'{len(rows)} matches'
        if len(rows) > page:
            count = f'{offset+1}–{offset+page} / {len(rows)}'
        put(y, left, header.upper(), 'coral' if search or self.options else 'dim', True,
            limit=size-len(count)-1)
        put(y, end-len(count), count, 'dim')
        hint = 'No matching commands.'
        if not rows:
            put(start, left, hint, 'sand')
        for j, (num, name) in enumerate(rows[offset:offset+page]):
            selected = offset+j == self.pos
            tail = '' if self.options or size < 44 else self.commands[num]
            if selected:
                hint = HELP.get(name.lower(), 'Select ' + name.lower() + '.') if self.options else ACTIONS[num][1]
                tail = '↵'
            number = f'{num:2}' if self.options else f'{num:02}'
            put(start+j, left, f' {number}  ', 'dim', selected=selected)
            room = size-6-len(tail)
            put(start+j, left+5, name.ljust(room), selected=selected, limit=room)
            put(start+j, end-len(tail)-1, tail+' ', 'dim', selected=selected)
        if self.number:
            choices = dict(rows) if self.options else dict(enumerate(a[0] for a in ACTIONS))
            hint = 'Back' if self.options and int(self.number) == 0 else choices.get(int(self.number), 'Invalid number')
        put(footer, pad, '─'*(end-pad), 'rule')
        put(footer+1, pad, hint, 'muted', limit=end-pad)
        line = footer + (3 if roomy else 2)
        prompt = 'Find a command…' if search else 'Choose a number…' if self.options else 'Number or search…'
        value = self.query if search else self.number
        put(line, pad, '❯', 'coral', True)
        put(line, pad+2, value or prompt, 'ink' if value else 'dim', limit=end-pad-3)
        put(line, min(end-1, pad+2+len(value) if value else pad+1), '▏', 'coral')
        keys = '↑ ↓ move   ↵ select   esc back' if search or self.options else '← → section   ↑ ↓ move   ↵ open   / search   0 exit'
        if w < 55 and not (search or self.options):
            keys = '←→ group  ↑↓ move  ↵  / find  q'
        put(h-1, pad, keys, 'muted', limit=end-pad)
        return screen.render()

    def select(self, title='', options=()):
        self.reset(title, options)
        fd = sys.stdin.fileno()
        original = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd)
            sys.stdout.write('\033[?1049h\033[?25l')
            previous = None
            while True:
                size = os.get_terminal_size(sys.stdout.fileno())
                if previous != size:
                    sys.stdout.write(self.draw(*size))
                    sys.stdout.flush()
                    previous = size
                if not select.select([fd], [], [], .2)[0]:
                    continue
                key = keypress(fd)
                if size.columns < 37 or size.lines < 16:
                    if key in ('q', 'esc'):
                        if options:
                            raise Back
                        return 0
                    continue
                choice = self.key(key)
                if choice is not None:
                    return choice
                previous = None
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, original)
            sys.stdout.write('\033[0m\033[?25h\033[?1049l')
            sys.stdout.flush()
