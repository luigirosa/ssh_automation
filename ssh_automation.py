#!/usr/bin/env python3
"""Run an interactive SSH command file on each host. Requires paramiko."""
import argparse
import codecs
import re
import sys
import time
from pathlib import Path

try:
    import paramiko
except ImportError:
    sys.exit('Install the dependency first: python -m pip install paramiko')


def load_hosts(path):
    hosts = []
    for number, line in enumerate(Path(path).read_text(encoding='utf-8-sig').splitlines(), 1):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        parts = line.strip().split(maxsplit=2)
        if len(parts) != 3 or not parts[2]:
            raise ValueError(f'HOSTS line {number}: expected hostname, username and password separated by spaces')
        hosts.append((parts[0], parts[1], parts[2]))
    if not hosts:
        raise ValueError('HOSTS file contains no hosts')
    return hosts


def load_commands(path):
    commands = []
    for number, line in enumerate(Path(path).read_text(encoding='utf-8-sig').splitlines(), 1):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        if len(line) < 4 or line[:3] not in ('WST', 'WRX', 'SND', 'SLP') or line[3] != ' ':
            raise ValueError(f'COMMANDS line {number}: expected WST, WRX, SND or SLP followed by a space')
        op, value = line[:3], line[4:]
        if op in ('WST', 'WRX') and not value:
            raise ValueError(f'COMMANDS line {number}: empty wait pattern')
        if op == 'WRX':
            try:
                value = re.compile(value)
            except re.error as exc:
                raise ValueError(f'COMMANDS line {number}: invalid regex: {exc}') from exc
        if op == 'SLP':
            if not value.isascii() or not value.isdecimal():
                raise ValueError(f'COMMANDS line {number}: sleep must be a non-negative integer in milliseconds')
            value = int(value)
        commands.append((number, op, value))
    if not commands:
        raise ValueError('COMMANDS file contains no commands')
    return commands


def wait_for(channel, pending, op, pattern, timeout, decoder):
    deadline = time.monotonic() + timeout
    while True:
        match = pattern.search(pending) if op == 'WRX' else None
        end = match.end() if match else (pending.find(pattern) + len(pattern) if op == 'WST' and pattern in pending else -1)
        if end >= 0:
            return pending[end:]
        if channel.recv_ready():
            data = channel.recv(32768)
            if not data:
                raise EOFError('SSH channel closed before the expected text arrived')
            decoded = decoder.decode(data)
            print(decoded, end='', flush=True)
            pending += decoded
        elif channel.closed or channel.exit_status_ready():
            raise EOFError('SSH channel closed before the expected text arrived')
        elif time.monotonic() >= deadline:
            shown = pattern.pattern if op == 'WRX' else pattern
            raise TimeoutError(f'timed out after {timeout:g}s waiting for {shown!r}')
        else:
            time.sleep(0.05)


def run_host(host, username, args, password, commands):
    client = paramiko.SSHClient()
    client.load_system_host_keys()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        client.connect(hostname=host, port=args.port, username=username, password=password,
                       key_filename=args.key, timeout=args.timeout, banner_timeout=args.timeout,
                       auth_timeout=args.timeout, look_for_keys=False, allow_agent=False)
        channel = client.invoke_shell(width=200, height=50)
        pending = ''
        decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
        for number, op, value in commands:
            try:
                if op in ('WST', 'WRX'):
                    pending = wait_for(channel, pending, op, value, args.timeout, decoder)
                elif op == 'SND':
                    # Text after SND is sent literally, followed by Enter.
                    channel.sendall((value + '\n').encode('utf-8'))
                else:
                    time.sleep(value / 1000)
            except (OSError, EOFError, TimeoutError, paramiko.SSHException) as exc:
                raise RuntimeError(f'COMMANDS line {number} ({op}): {exc}') from exc
        # Collect output already received after the final command; use a final WST/WRX to wait for completion.
        while channel.recv_ready():
            data = channel.recv(32768)
            if not data:
                break
            print(decoder.decode(data), end='', flush=True)
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('hosts', help='Hosts file: hostname, username and password per line, separated by whitespace')
    parser.add_argument('commands', help='Command file: WST, WRX, SND or SLP followed by a space and value')
    parser.add_argument('-p', '--port', type=int, default=22, help='SSH port (default: 22)')
    parser.add_argument('-k', '--key', help='SSH private key file')
    parser.add_argument('-t', '--timeout', type=float, default=30, help='Connection and each wait timeout in seconds (default: 30)')
    args = parser.parse_args()
    if args.timeout <= 0 or not 1 <= args.port <= 65535:
        parser.error('timeout must be positive and port must be between 1 and 65535')
    try:
        hosts = load_hosts(args.hosts)
        commands = load_commands(args.commands)
    except (OSError, UnicodeError, ValueError) as exc:
        parser.error(str(exc))
    failed = []
    for host, username, password in hosts:
        print(f'\n===== {host} =====', flush=True)
        try:
            run_host(host, username, args, password, commands)
            print(f'\n[{host}] completed', flush=True)
        except (OSError, EOFError, RuntimeError, paramiko.SSHException) as exc:
            print(f'\n[{host}] ERROR: {exc}', file=sys.stderr, flush=True)
            failed.append(host)
    if failed:
        print('\nFailed hosts: ' + ', '.join(failed), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
