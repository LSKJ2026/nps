#!/usr/bin/env python3
"""Run on VPS, then repeat with Mac NPC offline. Credentials never enter argv."""
import argparse
import getpass
import ipaddress
import subprocess

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--server', default='47.251.105.194')
p.add_argument('--port', type=int, default=10809)
a = p.parse_args()
if not 1 <= a.port <= 65535:
    p.error('invalid port')
user = input('VPS SOCKS username: ')
password = getpass.getpass('VPS SOCKS password: ')
if not user or not password or ':' in user:
    p.error('non-empty credentials required; username cannot contain colon')

def quote(s):
    if any(c in s for c in '\r\n\x00'):
        raise ValueError('control characters forbidden')
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'

def query(proxy=False, auth=None):
    cfg = ['silent', 'show-error', 'fail', 'connect-timeout = 10', 'max-time = 30',
           'url = "https://api.ipify.org"']
    if proxy:
        cfg += ['proxy = '+quote('socks5h://'+a.server+':'+str(a.port)),
                'noproxy = ""', 'proxy-user = '+quote(auth)]
    else:
        cfg += ['proxy = ""']
    r = subprocess.run(['curl', '--disable', '--config', '-'],
                       input='\n'.join(cfg)+'\n', text=True, capture_output=True)
    if r.returncode:
        raise RuntimeError('curl failed (exit %s); inspect connectivity/authentication' % r.returncode)
    return str(ipaddress.ip_address(r.stdout.strip()))

try:
    direct = query()
    proxied = query(True, user+':'+password)
    print('Server direct exit:', direct)
    print('SOCKS exit:', proxied)
    if direct != proxied:
        raise RuntimeError('exit IP mismatch; inspect routing/NAT before accepting')
    try:
        query(True, user+':'+password+'-invalid-auth-check')
    except RuntimeError:
        print('Invalid-password request rejected (repeat manually if server became unavailable).')
    else:
        raise RuntimeError('invalid password accepted; stop exposure and fix authentication')
    print('PASS: real HTTPS through SOCKS, matching exit IP. Repeat with Mac NPC offline.')
except (ValueError, RuntimeError) as e:
    p.exit(1, str(e)+'\n')
