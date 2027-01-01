"""Interactive host helpers. Each action returns to Nodal's main menu."""
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

from access import PRIVATE, STATS, allowed_networks, port_number

BBR_BACKUP = Path('/run/nodal-bbr.json')
TCP = 'net.ipv4.tcp_congestion_control'
QUEUE = 'net.core.default_qdisc'
PUBLIC = '0.0.0.0/0'


def select(options, ui=None):
    if ui:
        return str(ui.select('Host tools', options))
    green, plain = ('\033[32m', '\033[0m') if sys.stdout.isatty() else ('', '')
    for number, label in [*options, (0, 'Back to Main Menu')]:
        print(f'\t{green}{number}.{plain} {label}')
    return input('Choose an option: ').strip()


def agree(question):
    return input(question + ' [y/N] ').strip().lower() in ('y', 'yes')


def output(*command):
    return subprocess.run(command, check=True, text=True, stdout=subprocess.PIPE, timeout=15,
                          env=dict(os.environ, LC_ALL='C')).stdout.strip()


def tcp_rules():
    # Only derive rules from validated local configuration, never from free-form port input.
    import cli
    raw = cli.read_file(cli.STATE, cli.MAX_STATE)
    conf = cli.validate(cli.current(), raw)
    rules = {}
    if conf['PANEL_PORT'] != '0':
        for net in allowed_networks(conf['PANEL_ALLOW']):
            if not net.is_loopback:
                source = str(net.network_address) if net.prefixlen == 32 else str(net)
                rules[int(conf['PANEL_PORT']), source] = 'HTTPS panel'
    if conf['PUBLIC'] == '1':
        if conf['SUB_PORT'] != '0':
            rules[int(conf['SUB_PORT']), PUBLIC] = 'HTTPS subscriptions'
        state = json.loads(raw)
        if not state.get('paused'):
            for row in state['items']:
                if (row['enabled'] and row['network'] not in ('hysteria', 'kcp')
                        and row.get('listen', '') in ('', '0.0.0.0')
                        and any(client['enabled'] for client in row['clients'])):
                    rules[port_number(row['port'], inbound=True), PUBLIC] = 'Client inbound'
    return rules


def managed(status):
    # UFW's numbered output includes the exact protocol, direction, source and comment.
    rules = {}
    for line in status.splitlines():
        match = re.fullmatch(r'\[\s*(\d+)\]\s+(\d+)/tcp\s+ALLOW IN\s+(Anywhere|[0-9./]+)\s+'
                             r'#\s*Nodal-(\d+)-([0-9./]+)\s*', line.strip())
        if match:
            number, port, source, tag_port, tag_source = match.groups()
            source = PUBLIC if source == 'Anywhere' else source
            if port == tag_port and source == tag_source:
                try:
                    rules[port_number(port, inbound=True), str(ipaddress.IPv4Network(source)) if '/' in source
                          else str(ipaddress.IPv4Address(source))] = number
                except ValueError:
                    continue
    return rules


def ssh_ports():
    ports = {22}
    for name in ('SSH_CLIENT', 'SSH_CONNECTION'):
        fields = os.getenv(name, '').split()
        if fields and fields[-1].isdigit():
            ports.add(int(fields[-1]))
    # Include custom SSH listeners even if sudo has removed SSH_CONNECTION.
    for line in output('ss', '-H', '-ltnp').splitlines():
        fields = line.split()
        if len(fields) >= 4 and '"sshd"' in line:
            ports.add(int(fields[3].rsplit(':', 1)[-1]))
    return ports


def firewall(ui=None):
    if not shutil.which('ufw'):
        print('UFW is not installed. Manage the host firewall separately.')
        return
    status = output('ufw', 'status', 'numbered')
    print(status)
    if not status.startswith('Status: active'):
        print('Firewall unchanged. Nodal only manages rules on an active UFW firewall.')
        return
    action = select([(3, 'Open a Nodal TCP Port'), (4, 'Delete a Nodal TCP Rule'), (7, 'Firewall Status')], ui)
    if action == '7':
        print(output('ufw', 'status', 'verbose'))
        return
    if action not in ('3', '4'):
        return
    existing = managed(status)
    rules = tcp_rules() if action == '3' else existing
    protected = ssh_ports()
    options = []
    for (port, source), label in sorted(rules.items()):
        if port in protected:
            continue
        if action == '3' and (port, source) in existing:
            continue
        options.append((port, source))
        text = label if action == '3' else 'UFW rule ' + label
        print(f'\t{len(options)}. {text}  TCP {port} from {source}')
    if not options:
        print('No eligible Nodal rules. No changes made.')
        return
    choice = input('Select a rule [0 to return]: ').strip()
    if choice not in {str(i) for i in range(1, len(options)+1)}:
        return
    port, source = options[int(choice)-1]
    verb = 'Allow' if action == '3' else 'Revoke Nodal access on'
    if not agree(f'{verb} TCP {port} from {source}?'):
        return
    if output('ufw', 'status', 'numbered') != status or port in ssh_ports():
        raise ValueError('Firewall or SSH listeners changed. Review the rules again.')
    rule = ['allow', 'proto', 'tcp', 'from', source, 'to', PUBLIC,
            'port', str(port), 'comment', f'Nodal-{port}-{source}']
    if action == '3':
        if (port, source) not in tcp_rules():
            raise ValueError('Nodal settings changed. Review the rules again.')
        # Never take ownership of an existing untagged rule by replacing its comment.
        src = r'(?:Anywhere|0\.0\.0\.0/0)' if source == PUBLIC else re.escape(source)
        if re.search(rf'(?m)^\[\s*\d+\]\s+{port}/tcp\s+ALLOW IN\s+{src}(?:\s|$)', status):
            print('An existing rule already allows that source. It was left unchanged.')
            return
        command = ['ufw', *rule]
    else:
        # Deleting by rule number could remove a different entry after a concurrent edit.
        command = ['ufw', 'delete', *rule]
    subprocess.run(command, check=True, timeout=30)
    print(output('ufw', 'status', 'numbered'))


def ssh():
    print('SSH Port Forwarding Management')
    print('Use the private panel on the server or enter another TCP port to forward.')
    target = input('SSH login (user@server): ').strip()
    if not target:
        return
    if not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9:][a-zA-Z0-9.:-]*', target):
        raise ValueError('Use an SSH username and hostname or IP, for example admin@server.example.org.')
    local = input('Local port on your computer [9876]: ').strip() or '9876'
    remote = input(f'Server loopback port [{PRIVATE}]: ').strip() or str(PRIVATE)
    ssh_port = input('SSH server port [22]: ').strip() or '22'
    if not all(re.fullmatch('[0-9]{1,5}', v) and 1 <= int(v) <= 65535 for v in (local, remote, ssh_port)):
        raise ValueError('Use TCP port numbers from 1 to 65535.')
    if int(local) < 1024 or int(remote) == STATS:
        raise ValueError('Choose a local port above 1023 and keep the statistics port private.')
    print('Run this on your computer and keep the terminal open.')
    print(shlex.join(['ssh', '-NT', '-o', 'ExitOnForwardFailure=yes', '-p', str(int(ssh_port)), '-L',
                      f'127.0.0.1:{int(local)}:127.0.0.1:{int(remote)}', target]))
    if int(remote) == PRIVATE:
        print(f'Open http://127.0.0.1:{int(local)}/ and enter your PIN.')


def read_bbr():
    values = {key: output('sysctl', '-n', key) for key in (TCP, QUEUE)}
    if not all(re.fullmatch('[a-z0-9_-]{1,32}', v) for v in values.values()):
        raise ValueError('Unexpected sysctl output. Check the TCP and queue settings.')
    return values


def set_bbr(before, after):
    changed = []
    try:
        for key in (TCP, QUEUE):
            if before[key] != after[key]:
                output('sysctl', '-w', f'{key}={after[key]}')
                changed.append(key)
        if read_bbr() != after:
            raise ValueError('The kernel did not apply the requested settings.')
    except (OSError, ValueError, subprocess.SubprocessError):
        for key in reversed(changed):
            output('sysctl', '-w', f'{key}={before[key]}')
        raise


def bbr(ui=None):
    now = read_bbr()
    print(f'Current TCP congestion control: {now[TCP]}   Queue: {now[QUEUE]}')
    print('Host-wide changes last until reboot. Nodal preserves the previous values for rollback.')
    choice = select([(1, 'Enable BBR'), (2, 'Disable BBR and Restore Previous Settings')], ui)
    target = {TCP: 'bbr', QUEUE: 'fq'}
    if choice == '1':
        if now[TCP] == 'bbr':
            print('BBR is already enabled.')
            return
        if not agree('Use BBR and fq for new connections on this server?'):
            return
        with BBR_BACKUP.open('x') as file:
            json.dump(now, file)
        try:
            set_bbr(now, target)
        except (OSError, ValueError, subprocess.SubprocessError):
            if read_bbr() == now:
                BBR_BACKUP.unlink()
            raise
        print('BBR enabled until reboot.')
    elif choice == '2':
        if not BBR_BACKUP.is_file() or now != target:
            print('No matching Nodal-managed BBR settings to revert.')
            return
        old = json.loads(BBR_BACKUP.read_bytes())
        if (not isinstance(old, dict) or old.keys() != target.keys() or
                not all(isinstance(v, str) and re.fullmatch('[a-z0-9_-]{1,32}', v) for v in old.values())):
            raise ValueError('Invalid saved BBR settings.')
        if not agree(f'Restore {old[TCP]} and {old[QUEUE]} on this server?'):
            return
        set_bbr(now, old)
        BBR_BACKUP.unlink()
        print('Previous TCP and queue settings restored.')


def speedtest():
    binary = shutil.which('speedtest')
    try:
        provider = output(binary, '--version').lower() if binary else ''
    except (OSError, subprocess.SubprocessError):
        provider = ''
    if 'ookla' not in provider:
        print('Install the official Speedtest CLI by Ookla for Ubuntu from https://www.speedtest.net/apps/cli')
        print('Check speedtest --version for Ookla, then return to this menu.')
        return
    print('The test contacts external servers, shares your public IP and can consume substantial bandwidth.')
    if agree('Run Speedtest by Ookla now?'):
        # Let the official client display its own license and privacy prompts.
        subprocess.run([binary], check=True, timeout=240)


def run(action, ui=None):
    functions = {'firewall': firewall, 'ssh': ssh, 'bbr': bbr, 'speedtest': speedtest}
    if action not in functions:
        raise ValueError('Unknown host utility.')
    if action in ('firewall', 'bbr'):
        functions[action](ui)
    else:
        functions[action]()
