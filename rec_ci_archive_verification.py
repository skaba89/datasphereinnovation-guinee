"""Validate CI evidence ZIP in memory, without extracting files.

The expected archive digest must originate from a trusted source. This pure
validator does not authenticate metadata or establish VPS image equivalence.
"""
import hashlib
import hmac
import io
import json
import re
import stat
import zipfile

from rec_ci_qualification_evidence import bind,unique
from rec_isolated_docker_lifecycle import exact_result

MAX_ARCHIVE=1048576
MAX_MEMBER=65536
NAMES={'report.json','evidence.json'}


def verify_archive(raw,*,expected_digest,expected_size,commit,run_id,attempt):
    checks=dict(archive_digest=False,archive_members=False,report_binding=False)
    result=dict(status='BLOCKED',scope='ci_archive_validation',checks=checks,
                metadata_authenticated=False,artifact_bytes_verified=False,
                provenance_authenticated=False,vps_image_equivalence_verified=False,
                operational_permit=False,production_authorized=False,activation_executed=False)
    try:
        if (type(raw) is not bytes or type(expected_size) is not int
            or not 0<expected_size<=MAX_ARCHIVE or len(raw)!=expected_size
            or not re.fullmatch(r'sha256:[0-9a-f]{64}',expected_digest)
            or type(run_id) is not int or run_id<=0 or type(attempt) is not int or attempt<=0):
            raise ValueError('invalid archive identity')
        checks['archive_digest']=hmac.compare_digest('sha256:'+hashlib.sha256(raw).hexdigest(),expected_digest)
        if not checks['archive_digest']:
            return result
        members={}
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            infos=archive.infolist()
            if len(infos)!=2 or {i.filename for i in infos}!=NAMES:
                raise ValueError('unexpected archive members')
            for info in infos:
                mode=stat.S_IFMT(info.external_attr>>16)
                if (info.orig_filename!=info.filename or info.is_dir()
                    or mode not in (0,stat.S_IFREG) or info.flag_bits&1
                    or info.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)
                    or not 0<info.file_size<=MAX_MEMBER):
                    raise ValueError('unsafe archive member')
                with archive.open(info) as stream:
                    data=stream.read(MAX_MEMBER+1)
                if len(data)!=info.file_size or len(data)>MAX_MEMBER:
                    raise ValueError('member size mismatch')
                members[info.filename]=data
        checks['archive_members']=True
        envelope=json.loads(members['evidence.json'],object_pairs_hook=unique)
        if type(envelope) is not dict:
            raise ValueError('invalid envelope')
        expected=bind(members['report.json'],revision=commit,image=envelope['ci_image_id'],
            repository='skaba89/datasphereinnovation-guinee',run_id=str(run_id),
            attempt=str(attempt),event='push',ref='refs/heads/main')
        checks['report_binding']=exact_result(envelope,expected)
        if all(checks.values()):
            result.update(status='PASS',artifact_bytes_verified=True,git_commit=commit,
                          ci_image_id=expected['ci_image_id'],run_id=run_id,run_attempt=attempt,
                          archive_sha256=expected_digest,report_sha256=expected['report_sha256'])
    except Exception:
        pass
    return result
