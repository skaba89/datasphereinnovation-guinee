"""Bounded artifact download from GitHub, with credential-free storage redirect."""
import http.client
import re
import ssl
from urllib.parse import urlsplit

from rec_ci_readonly_client import HOST,PREFIX,TIMEOUT
from rec_ci_archive_verification import MAX_ARCHIVE,verify_archive
from rec_ci_run_verification import positive


def storage_target(location):
    if not isinstance(location,str) or len(location)>8192 or any(ord(c)<33 or ord(c)>126 for c in location):
        raise ValueError('invalid redirect')
    u=urlsplit(location)
    # GitHub Actions artifact storage currently uses Azure blob storage.
    # No arbitrary host, userinfo, custom port or additional redirect.
    if (u.scheme!='https' or not re.fullmatch(r'[a-z0-9]{3,24}\.blob\.core\.windows\.net',u.netloc)
        or not u.path.startswith('/') or u.path.startswith('//') or not u.query or u.fragment):
        raise ValueError('unsupported artifact storage')
    return u.hostname,u.path+'?'+u.query


def download(token,artifact_id,*,expected_size,connection_factory=http.client.HTTPSConnection):
    if (not isinstance(token,str) or not re.fullmatch(r'[A-Za-z0-9_]{20,512}',token)
        or not positive(artifact_id) or type(expected_size) is not int
        or not 0<expected_size<=MAX_ARCHIVE):
        raise ValueError('invalid download parameters')
    def request(host,path,headers,redirect=False):
        conn=connection_factory(host,443,timeout=TIMEOUT,context=ssl.create_default_context())
        try:
            conn.request('GET',path,headers=headers)
            response=conn.getresponse()
            if redirect and response.status==302:
                locations=[v for k,v in response.getheaders() if k.lower()=='location']
                if len(locations)!=1:
                    raise ValueError('ambiguous redirect')
                return storage_target(locations[0])
            if response.status!=200:
                raise ValueError('download rejected')
            raw=response.read(expected_size+1)
            if len(raw)!=expected_size:
                raise ValueError('archive size mismatch')
            return raw
        finally:
            conn.close()
    try:
        result=request(HOST,PREFIX+f'artifacts/{artifact_id}/zip',
            {'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json',
             'X-GitHub-Api-Version':'2022-11-28','User-Agent':'DSIG-REC-evidence'},True)
        if isinstance(result,tuple):
            host,path=result
            result=request(host,path,{'Accept':'application/zip','User-Agent':'DSIG-REC-evidence'})
        return result
    except Exception:
        # Never propagate signed URLs, token, response content or network errors.
        raise ValueError('artifact download rejected') from None


def download_verified(token,*,artifact_id,expected_size,expected_digest,commit,run_id,attempt,
                      connection_factory=http.client.HTTPSConnection):
    try:
        raw=download(token,artifact_id,expected_size=expected_size,connection_factory=connection_factory)
        return verify_archive(raw,expected_size=expected_size,expected_digest=expected_digest,
                              commit=commit,run_id=run_id,attempt=attempt)
    except Exception:
        return dict(status='BLOCKED',scope='ci_archive_download',artifact_bytes_verified=False,
                    provenance_authenticated=False,operational_permit=False,
                    production_authorized=False,activation_executed=False)
