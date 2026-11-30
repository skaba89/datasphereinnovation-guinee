"""Read-only fixed-loopback probes, no redirects and no credentials."""
import http.client
import json
import subprocess
from rec_backup_journal_gate import generation
from rec_transaction_journal import digest
from rec_live_preflight import command

def probe(path):
    if path not in ('/api/health','/api/ready'):
        raise ValueError('unsupported probe path')
    connection=http.client.HTTPConnection('127.0.0.1',8300,timeout=5)
    try:
        connection.request('GET',path,headers={'Host':'rec.dsig-consulting.com','X-Forwarded-Proto':'https'})
        response=connection.getresponse()
        raw=response.read(4097)
        if response.status!=200 or len(raw)>4096:
            raise ValueError('probe rejected')
        return json.loads(raw)
    finally:
        connection.close()

def review(manifest,*,expected_generation_sha256,invoke=command,request=probe):
    result=dict(status='BLOCKED',scope='rec_loopback_readiness',operational_permit=False,
                production_authorized=False,activation_executed=False,business_validation_verified=False)
    try:
        before=generation(manifest,invoke)
        if digest(list(before))!=expected_generation_sha256:
            return result
        health=request('/api/health')
        ready=request('/api/ready')
        if health.get('status')!='ok' or ready.get('status')!='ready':
            return result
        if generation(manifest,invoke)!=before:
            return result
        result.update(status='PASS',generation_sha256=expected_generation_sha256)
    except (OSError,ValueError,TypeError,AttributeError,KeyError,http.client.HTTPException,subprocess.SubprocessError):
        pass
    return result
