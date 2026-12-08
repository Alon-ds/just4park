#!/usr/bin/env python3
"""Repair the known local V45 routing configuration; retain original container."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.request
import uuid

NAME = 'j4p-canonical-public-lots-6b506f23-v45'
IMAGE = 'just4park-v45-api:6b506f23'
KEY_DIR = Path.home() / '.aws/just4park-routing'
ENV = {
    'AWS_REGION': 'us-east-1',
    'AWS_LOCATION_API_KEY_FILE': '/run/aws/location-api-key',
    'SEARCH_V2_ROUTING_ENABLED': 'true',
    'SEARCH_V2_ROUTE_CALLS_PER_DAY': '2000',
}
PORTS = {'8002/tcp': [{'HostIp': '127.0.0.1', 'HostPort': '18102'}]}


def run(*args, input=None, timeout=35):
    result = subprocess.run(args, input=input, text=True, capture_output=True, timeout=timeout)
    if result.returncode:
        # Never include captured output or request bodies: they may contain secrets.
        raise RuntimeError(f'{args[0]} {args[1]} failed (exit {result.returncode})')
    return result.stdout.strip()


def inspect(name):
    return json.loads(run('docker', 'inspect', '--type', 'container', name))[0]


def health(url):
    with urllib.request.urlopen(url, timeout=3) as response:
        data = json.load(response)
    return data.get('status') == 'ok' and data.get('service') == 'public-lots-service' and data.get('db') == 'up'


def wait_health(url):
    for _ in range(20):
        try:
            if health(url):
                return
        except (OSError, ValueError):
            pass
        time.sleep(1)
    raise RuntimeError('Public-lots health/DB check failed')


def main():
    old = inspect(NAME)
    old_id = old['Id']
    host = old['HostConfig']
    cfg = old['Config']
    if not old['State']['Running'] or cfg['Image'] != IMAGE:
        raise RuntimeError('Expected running V45 image not found; no change made')
    if host['NetworkMode'] != 'bridge' or old['Mounts'] or host['PortBindings'] != PORTS or host.get('AutoRemove'):
        raise RuntimeError('Container configuration changed; no change made')
    key = KEY_DIR / 'location-api-key'
    if not key.is_file() or not os.access(key, os.R_OK) or key.stat().st_size == 0:
        raise RuntimeError('Existing API key missing or unreadable; no change made')
    marker = 'j4p-aws-preflight-' + uuid.uuid4().hex
    if not health('http://127.0.0.1:5199/api/lots/health?probe=' + marker):
        raise RuntimeError('Frontend health check failed; no change made')
    if marker not in run('docker', 'logs', '--since', '1m', old_id):
        # Uvicorn access logs may be on stderr depending on configuration.
        logs = subprocess.run(['docker', 'logs', '--since', '1m', old_id], capture_output=True, text=True, timeout=15)
        if marker not in logs.stdout + logs.stderr:
            raise RuntimeError('Cannot confirm 5199 targets V45; no change made')
    print('Verified active V45 and existing key. Preparing replacement.', flush=True)
    context = run('docker', 'context', 'show')
    endpoint = run('docker', 'context', 'inspect', context, '--format', '{{.Endpoints.docker.Host}}')
    if os.environ.get('DOCKER_HOST') and not os.environ.get('DOCKER_CONTEXT'):
        endpoint = os.environ['DOCKER_HOST']
    if not endpoint.startswith('unix://'):
        raise RuntimeError('Expected local Docker Unix socket; no change made')
    socket = endpoint[len('unix://'):]
    api_version = run('docker', 'version', '--format', '{{.Server.APIVersion}}')
    if not re.fullmatch(r'\d+\.\d+', api_version):
        raise RuntimeError('Unrecognized Docker API version; no change made')
    base = 'http://localhost/v' + api_version
    curl = ('curl', '--silent', '--show-error', '--fail', '--max-time', '20', '--unix-socket', socket)
    check = json.loads(run(*curl, base + '/containers/' + old_id + '/json'))
    if check['Id'] != old_id:
        raise RuntimeError('Docker context mismatch; no change made')
    stamp = time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    backup = NAME + '-rollback-' + stamp
    candidate = NAME + '-aws-' + stamp
    config = dict(cfg)
    config['Image'] = old['Image']  # immutable image ID, not a potentially moved tag
    if config.get('Hostname') == old_id[:12]:
        config['Hostname'] = ''
    config['Env'] = [v for v in cfg.get('Env', []) if v.split('=', 1)[0] not in ENV]
    config['Env'] += [f'{k}={v}' for k, v in ENV.items()]
    host = dict(host)
    # Mount only the key, not the rest of the host AWS credentials.
    host['Mounts'] = [{'Type': 'bind', 'Source': str(key), 'Target': '/run/aws/location-api-key', 'ReadOnly': True}]
    config['HostConfig'] = host
    response = json.loads(run(*curl, '-H', 'Content-Type: application/json', '-X', 'POST', '--data-binary', '@-', base + '/containers/create?name=' + candidate, input=json.dumps(config)))
    new_id = response['Id']
    new = inspect(new_id)
    if new['Image'] != old['Image'] or new['HostConfig']['PortBindings'] != PORTS:
        raise RuntimeError('Replacement configuration mismatch; original untouched')
    if not all(f'{k}={v}' in new['Config']['Env'] for k, v in ENV.items()):
        raise RuntimeError('Replacement routing configuration mismatch; original untouched')
    print('Replacement created; stopping only the original public-lots container.', flush=True)
    stopped = False
    renamed = False
    try:
        # Recheck ownership immediately before switching.
        if inspect(NAME)['Id'] != old_id:
            raise RuntimeError('Concurrent runtime change detected')
        stopped = True
        run('docker', 'stop', '-t', '10', old_id)
        run('docker', 'rename', old_id, backup)
        renamed = True
        run('docker', 'rename', new_id, NAME)
        run('docker', 'start', new_id)
        wait_health('http://127.0.0.1:18102/health')
        verify = '''from datetime import datetime, UTC, timedelta
from pathlib import Path
from services.shared.config import settings
from services.public_lots_service.services.routing_policy import make_routes_client
from services.public_lots_service.services.navigation_provider import driving_seconds
assert settings.SEARCH_V2_ROUTING_ENABLED
assert Path(settings.AWS_LOCATION_API_KEY_FILE).is_file()
print(driving_seconds(make_routes_client(), (31.973,34.789), (32.0776,34.7748), datetime.now(UTC)+timedelta(minutes=30)))'''
        result = subprocess.run(['docker', 'exec', new_id, 'python', '-c', verify], capture_output=True, text=True, timeout=25)
        if result.returncode or not re.fullmatch(r'[1-9][0-9]*', result.stdout.strip()):
            diagnostic = re.search(r'diagnostic_code=([A-Z_]+)', result.stdout + result.stderr)
            raise RuntimeError('AWS route verification failed' + (': ' + diagnostic[1] if diagnostic else ''))
        marker = 'j4p-aws-postflight-' + uuid.uuid4().hex
        if not health('http://127.0.0.1:5199/api/lots/health?probe=' + marker):
            raise RuntimeError('Frontend proxy health failed after switch')
        logs = subprocess.run(['docker', 'logs', '--since', '1m', new_id], capture_output=True, text=True, timeout=15)
        if marker not in logs.stdout + logs.stderr:
            raise RuntimeError('Frontend proxy did not reach replacement')
        print('AWS ETA seconds:', result.stdout.strip())
        print('Backend health, DB and 5199 proxy: OK')
        print('Previous container retained:', backup)
        print('Manual rollback, if needed:')
        print(f'docker stop {NAME} && docker rename {NAME} {candidate} && docker rename {backup} {NAME} && docker start {NAME}')
    except BaseException as error:
        if stopped:
            print('Verification/switch failed; attempting rollback.', flush=True)
            try:
                if inspect(new_id)['State']['Running']:
                    run('docker', 'stop', '-t', '10', new_id)
                if inspect(new_id)['Name'] == '/' + NAME:
                    run('docker', 'rename', new_id, candidate)
                if renamed or inspect(old_id)['Name'] == '/' + backup:
                    run('docker', 'rename', old_id, NAME)
                if not inspect(old_id)['State']['Running']:
                    run('docker', 'start', old_id)
                wait_health('http://127.0.0.1:18102/health')
                print('Original runtime restored; original routing configuration unchanged.')
            except BaseException:
                print('Rollback could not be fully verified. Do not delete containers. Original ID:', old_id[:12], 'Replacement ID:', new_id[:12], file=sys.stderr)
        raise error


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, KeyboardInterrupt, OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        print('Stopped:', str(e) if isinstance(e, RuntimeError) else type(e).__name__, file=sys.stderr)
        sys.exit(1)
