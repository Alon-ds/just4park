#!/usr/bin/env bash
# just4park local AWS connectivity doctor. macOS/Linux; Python 3 + AWS CLI + Docker Compose.
set -eu
J4P_DEFAULT_PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export J4P_DEFAULT_PROJECT
exec python3 - "$@" <<'PY'
import argparse
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

p = argparse.ArgumentParser(prog='aws-connect.sh', description='just4park AWS connectivity doctor (read-only by default)')
p.add_argument('--update-ip', action='store_true', help='allow current IPv4 /32 on the verified development RDS security group if necessary')
p.add_argument('--route-test', action='store_true', help='make one real, potentially billable AWS Location Routes V2 request from public-lots-service')
p.add_argument('--s3-bucket', help='override archive bucket discovery for public-lots-service (HEAD only)')
p.add_argument('--project', default=os.environ['J4P_DEFAULT_PROJECT'], help='local Compose project directory (default: the repository containing this script)')
a = p.parse_args()
ACCOUNT = '228281126655'
REGION = 'us-east-1'
INSTANCE = 'just4park-dev'
SG = 'sg-06f91f92749322e0b'
PORT = 5432
ROOT = Path(a.project).expanduser().resolve()
ENV = dict(os.environ, AWS_PAGER='', AWS_MAX_ATTEMPTS='2', AWS_RETRY_MODE='standard')
failures = []
warnings = []

def report(level, msg):
    print(f'[{level}] {msg}', flush=True)
    if level == 'FAIL': failures.append(msg)
    if level == 'WARN': warnings.append(msg)

def run(args, timeout=30, data=None):
    try:
        r = subprocess.run(args, input=data, capture_output=True, text=True, cwd=str(ROOT), env=ENV, timeout=timeout)
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except subprocess.TimeoutExpired:
        return 124, '', 'Timeout'
    except OSError:
        return 127, '', 'Command unavailable'

def safe_error(err):
    m = re.search(r'An error occurred \(([A-Za-z0-9_.-]+)\)', err)
    if m: return m.group(1)
    for name in ('ExpiredToken', 'UnauthorizedSSOTokenError', 'InvalidClientTokenId', 'AccessDenied', 'Unable to locate credentials', 'SSO', 'Timeout', 'Command unavailable'):
        if name.lower() in err.lower(): return name
    return 'command failed; inspect locally without sharing secrets'

def aws(*args):
    return run(['aws', '--region', REGION, '--cli-connect-timeout', '5', '--cli-read-timeout', '10', '--output', 'json', *args], timeout=40)

def aws_json(*args):
    code, out, err = aws(*args)
    if code: raise RuntimeError(safe_error(err))
    try: return json.loads(out)
    except ValueError: raise RuntimeError('Invalid JSON from AWS CLI')

def tcp(host, port):
    # Run in a bounded child to cover DNS resolution as well as TCP.
    code, _, _ = run([sys.executable, '-c', 'import socket,sys; s=socket.create_connection((sys.argv[1],int(sys.argv[2])),timeout=5); s.close()', host, str(port)], timeout=8)
    return code == 0

def public_ipv4():
    code, out, err = run(['curl','-4','-fsS','--max-time','8','https://checkip.amazonaws.com'], timeout=12)
    if code: raise RuntimeError('Cannot determine public IPv4')
    try: ip = ipaddress.IPv4Address(out)
    except ValueError: raise RuntimeError('Invalid public IPv4 response')
    if not ip.is_global: raise RuntimeError('Public IPv4 response is not globally routable')
    return ip

def read_rules():
    return aws_json('ec2','describe-security-group-rules','--filters',f'Name=group-id,Values={SG}')['SecurityGroupRules']

def covers(rule, ip):
    if rule.get('IsEgress') is not False or not rule.get('CidrIpv4'): return False
    try:
        if ip not in ipaddress.ip_network(rule['CidrIpv4']): return False
    except ValueError: return False
    proto = str(rule.get('IpProtocol'))
    return proto == '-1' or (proto in ('tcp','6') and rule.get('FromPort', 65536) <= PORT <= rule.get('ToPort', -1))

def health(port, service=None):
    url = f'http://127.0.0.1:{port}/health' if service else f'http://127.0.0.1:{port}/login'
    code, out, err = run(['curl','--noproxy','127.0.0.1','-sS','--max-time','8','-w','\n%{http_code}',url], timeout=12)
    label = service or 'frontend'
    if code or '\n' not in out:
        report('FAIL', f'{label} :{port}: HTTP unavailable')
        return
    body, status = out.rsplit('\n',1)
    if status != '200':
        report('FAIL', f'{label} :{port}: HTTP {status}')
        return
    if not service:
        report('OK', f'frontend :{port}: HTTP 200 (HTML only)')
        return
    try: obj = json.loads(body)
    except ValueError:
        report('FAIL', f'{label}: invalid health JSON'); return
    if not isinstance(obj,dict) or obj.get('status') != 'ok' or obj.get('service') != service or (port != 8006 and obj.get('db') != 'up'):
        report('FAIL', f'{label} :{port}: unexpected health status or database not up'); return
    report('OK', f'{label} :{port}: HTTP 200' + (' / db up' if port != 8006 else ''))

CONTAINER_TCP = '''import socket,sys
from urllib.parse import urlsplit
import os
try:
 u=urlsplit(os.environ.get('DATABASE_URL',''))
 if u.hostname != sys.argv[1] or (u.port or 5432) != int(sys.argv[2]):
  print('CONFIG_MISMATCH'); sys.exit(2)
 with socket.create_connection((u.hostname,u.port or 5432),timeout=5): pass
 print('OK')
except Exception as e:
 print(type(e).__name__); sys.exit(1)
'''

CONTAINER_AWS = '''import os, sys, re, json
from urllib.parse import urlsplit
try:
 import boto3
 from botocore.config import Config
except ImportError:
 print(json.dumps([['WARN','boto3 unavailable']])); sys.exit(0)
region, account, mode, bucket, route = sys.argv[1:]
results=[]
config=Config(connect_timeout=4,read_timeout=6,retries={'total_max_attempts':1})
def result(level,msg): results.append([level,msg])
def error(e):
 code=getattr(e,'response',{}).get('Error',{}).get('Code')
 return str(code) if code and re.fullmatch(r'[A-Za-z0-9_.-]+',str(code)) else type(e).__name__
s=boto3.Session()
try:
 ident=s.client('sts',region_name=region,config=config).get_caller_identity()
 if ident.get('Account') != account:
  result('FAIL','AWS identity belongs to a different account'); print(json.dumps(results)); sys.exit(0)
 result('OK','AWS SDK credentials / STS')
except Exception as e:
 result('FAIL','AWS SDK credentials / STS: '+error(e))
 # Still try explicit S3/route checks: scoped credentials may differ from STS.
if mode=='parking':
 candidates=set()
 def valid(v):
  return bool(re.fullmatch(r'[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]',v))
 if bucket:
  candidates.add(bucket)
 else:
  for k,v in os.environ.items():
   u=k.upper()
   if ('S3' in u or 'ARCHIVE' in u or 'PARKING' in u or 'GIS' in u) and 'BUCKET' in u and valid(v): candidates.add(v)
   elif ('S3' in u or 'ARCHIVE' in u or 'GIS' in u) and v.startswith('s3://'):
    b=urlsplit(v).netloc
    if valid(b): candidates.add(b)
 if not candidates: result('WARN','S3 archive bucket not discovered; use --s3-bucket')
 for b in sorted(candidates):
  if not valid(b): result('FAIL','Invalid bucket name'); continue
  try:
   s.client('s3',region_name=region,config=config).head_bucket(Bucket=b,ExpectedBucketOwner=account)
   result('OK','S3 HEAD '+b+' (access only; no write verified)')
  except Exception as e: result('WARN','S3 HEAD '+b+': '+error(e)+' (check ListBucket permission)')
 if route=='1':
  try:
   r=s.client('geo-routes',region_name=region,config=config).calculate_routes(Origin=[34.7748,32.0776],Destination=[34.7818,32.0853],TravelMode='Car',DepartNow=True)
   routes=r.get('Routes',[])
   if routes: result('OK','AWS Location Routes V2 returned a route (SDK identity)')
   else: result('FAIL','AWS Location returned no route')
  except Exception as e: result('FAIL','AWS Location Routes V2: '+error(e))
 else: result('SKIP','AWS Location live route: use --route-test (may incur a charge)')
print(json.dumps(results))
'''

def container_aws(service, mode):
    code,out,err = run(['docker','compose','exec','-T',service,'python','-c',CONTAINER_AWS,REGION,ACCOUNT,mode,a.s3_bucket or '',str(int(a.route_test))],timeout=65)
    if code:
        report('FAIL',f'{service}: AWS SDK check failed or timed out'); return
    try:
        rows = json.loads(out)
        if not isinstance(rows,list): raise ValueError()
        for level,msg in rows:
            if level not in ('OK','FAIL','WARN','SKIP') or not isinstance(msg,str): raise ValueError()
            report(level,f'{service}: {msg}')
    except (ValueError,TypeError): report('FAIL',f'{service}: invalid SDK probe output')

if not ROOT.is_dir(): sys.exit(f'Project directory not found: {ROOT}')
if a.s3_bucket and not re.fullmatch(r'[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]',a.s3_bucket): p.error('invalid --s3-bucket name')
print(f'just4park AWS CONNECT | {REGION} | {"UPDATE IP" if a.update_ip else "READ ONLY"}',flush=True)
endpoint = None
try:
    ident = aws_json('sts','get-caller-identity')
    if ident.get('Account') != ACCOUNT: raise RuntimeError('Wrong AWS account; no network change allowed')
    report('OK','Host AWS identity: expected account')
    instances = aws_json('rds','describe-db-instances','--db-instance-identifier',INSTANCE)['DBInstances']
    if len(instances)!=1: raise RuntimeError('Unexpected RDS instance count')
    db = instances[0]
    if db.get('DBInstanceIdentifier') != INSTANCE or db.get('Endpoint',{}).get('Port') != PORT: raise RuntimeError('Unexpected RDS identity or port')
    if not any(g.get('VpcSecurityGroupId') == SG and g.get('Status') == 'active' for g in db.get('VpcSecurityGroups',[])): raise RuntimeError('Expected security group not active on RDS; no change allowed')
    endpoint = db['Endpoint']['Address']
    report('OK' if db.get('DBInstanceStatus')=='available' else 'FAIL',f'RDS {INSTANCE}: {db.get("DBInstanceStatus")} / public={db.get("PubliclyAccessible")}')
    reachable=tcp(endpoint,PORT)
    ip=public_ipv4()
    report('OK',f'Current public IPv4: {ip}')
    rules=read_rules()
    matching=[r for r in rules if covers(r,ip)]
    if any(r.get('CidrIpv4')=='0.0.0.0/0' and covers(r,ip) for r in rules): report('WARN','Existing unrestricted IPv4 ingress for PostgreSQL; review manually')
    if reachable: report('OK','Mac -> RDS TCP 5432 (no change needed)')
    elif matching: report('FAIL','Mac -> RDS TCP timeout despite matching ingress; inspect routing/VPC/network')
    elif not a.update_ip: report('FAIL','Mac -> RDS TCP unreachable; current IPv4 not allowed in target SG; use --update-ip if appropriate')
    elif db.get('DBInstanceStatus') != 'available' or db.get('PubliclyAccessible') is not True:
        report('FAIL','RDS is not available/public; refusing ingress change')
    else:
        if public_ipv4()!=ip: raise RuntimeError('Public IP changed during checks; rerun')
        permissions=[{'IpProtocol':'tcp','FromPort':PORT,'ToPort':PORT,'IpRanges':[{'CidrIp':f'{ip}/32','Description':'just4park-aws-connect-managed'}]}]
        code,out,err=aws('ec2','authorize-security-group-ingress','--group-id',SG,'--ip-permissions',json.dumps(permissions))
        if code and 'InvalidPermission.Duplicate' not in err: raise RuntimeError('Ingress update failed: '+safe_error(err))
        if not any(covers(r,ip) for r in read_rules()): raise RuntimeError('Ingress update not verified')
        report('OK',f'Ingress verified: {ip}/32 TCP 5432; existing rules unchanged')
        reachable=False
        for i in range(4):
            if tcp(endpoint,PORT): reachable=True; break
            if i<3: time.sleep(2)
        report('OK' if reachable else 'FAIL','Mac -> RDS TCP 5432 after update: '+('connected' if reachable else 'still unreachable'))
except (RuntimeError,KeyError,ValueError,TypeError) as e:
    report('FAIL',f'AWS/RDS preflight: {e}')

code,out,err=run(['docker','compose','ps','--status','running','--services'],timeout=15)
if code: report('FAIL','Docker Compose unavailable or project not resolved')
else:
    running=set(out.splitlines())
    if endpoint and 'user-service' in running:
        code,out,err=run(['docker','compose','exec','-T','user-service','python','-c',CONTAINER_TCP,endpoint,str(PORT)],timeout=12)
        if not code and out=='OK': report('OK','user-service -> configured RDS TCP 5432')
        else: report('FAIL','user-service -> RDS TCP/config check failed'+(' (DATABASE_URL mismatch)' if out=='CONFIG_MISMATCH' else ''))
    else: report('FAIL','user-service RDS TCP probe unavailable')
    for service,mode in [('public-lots-service','parking'),('appeals-service','appeals')]:
        if service in running: container_aws(service,mode)
        else: report('FAIL',f'{service}: not running')
    if 'frontend' not in running: report('FAIL','frontend is not running in this Compose project')
    for port, service in enumerate(('user-service','public-lots-service','marketplace-service','ai-service','appeals-service','cv-edge-service'),8001):
        if service not in running: report('FAIL',f'{service}: not running in this Compose project')
        else: health(port,service)
    if 'frontend' in running: health(5199)
print('\nRESULT: '+('FAIL' if failures else 'WARN' if warnings else 'OK')+f' | {len(failures)} failure(s), {len(warnings)} warning(s)',flush=True)
print('No database writes, password changes, Git changes, restarts or rule deletions performed. Login/GIS ingestion/S3 writes are not verified by these probes.',flush=True)
sys.exit(1 if failures else 2 if warnings else 0)
PY
