"""Strict read-only inspection of Docker save archives, never extraction/load.

Supports the content-addressed Docker save format with one untagged image.
Legacy formats and ambiguous OCI metadata are intentionally rejected.
Caller must supply an authenticated archive digest and keep verified bytes
immutable until any later load. This module alone grants no load permission.
"""
import gzip
import hashlib
import json
import re
import tarfile
import zlib
import tempfile

from rec_registry_reader import decode

LIMIT=1024*1024*1024
JSON_LIMIT=1024*1024
HEX=r'[0-9a-f]{64}'
BLOB=r'blobs/sha256/'+HEX
META={'manifest.json','index.json','oci-layout','repositories'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class BoundedReader:
    def __init__(self,stream,limit):
        self.stream,self.limit,self.count=stream,limit,0

    def read(self,size):
        if size<0:
            raise ValueError('unbounded read')
        raw=self.stream.read(min(size,self.limit-self.count+1))
        self.count+=len(raw)
        if self.count>self.limit:
            raise ValueError('outer archive limit')
        return raw


def gzip_diff_id(source,remaining):
    """Hash decompressed bytes, rejecting extra gzip streams and trailing data."""
    decoder=zlib.decompressobj(16+zlib.MAX_WBITS)
    h=hashlib.sha256()
    total=0
    for chunk in iter(lambda:source.read(65536),b''):
        while chunk:
            raw=decoder.decompress(chunk,min(1024*1024,remaining-total+1))
            total+=len(raw)
            if total>remaining or decoder.unused_data:
                raise ValueError('invalid compressed layer')
            h.update(raw)
            chunk=decoder.unconsumed_tail
    if not decoder.eof or not total:
        raise ValueError('truncated compressed layer')
    return 'sha256:'+h.hexdigest(),total


def inspect(stream,*,image_id,commit,uncompressed_size):
    """Read gzip stream, validate outer TAR and exact config/layer digests."""
    checks=dict(members=False,manifest=False,config=False,layers=False,oci_index=False)
    result=dict(status='BLOCKED',scope='docker_save_tar_policy',checks=checks,
                image_loaded=False,operational_permit=False,production_authorized=False,
                activation_executed=False,provenance_authenticated=False)
    try:
        if (not re.fullmatch('sha256:'+HEX,image_id)
            or not re.fullmatch(r'[0-9a-f]{40}',commit)
            or type(uncompressed_size) is not int or not 0<uncompressed_size<=LIMIT):
            raise ValueError('invalid expected identity')
        members={}
        metadata={}
        total=0
        diff_ids={}
        expanded=0
        with gzip.GzipFile(fileobj=stream,mode='rb') as gz:
            bounded=BoundedReader(gz,uncompressed_size)
            with tarfile.open(fileobj=bounded,mode='r|') as tar:
                for member in tar:
                    name=member.name
                    if name in members or len(members)>=256:
                        raise ValueError('duplicate or excessive members')
                    if member.isdir() and name in ('blobs','blobs/sha256'):
                        members[name]=None
                        continue
                    if (not member.isfile() or member.issparse() or member.pax_headers
                        or not (name in META or re.fullmatch(BLOB,name))
                        or not 0<member.size<=LIMIT):
                        raise ValueError('unexpected member')
                    total+=member.size
                    if total>uncompressed_size:
                        raise ValueError('archive payload limit')
                    source=tar.extractfile(member)
                    if source is None:
                        raise ValueError('missing member')
                    h=hashlib.sha256()
                    small=bytearray()
                    count=0
                    compressed=False
                    with source, tempfile.TemporaryFile() as spool:
                        for chunk in iter(lambda:source.read(1024*1024),b''):
                            count+=len(chunk)
                            if count>member.size:
                                raise ValueError('member limit')
                            h.update(chunk)
                            if count==len(chunk):
                                compressed=chunk.startswith(b'\x1f\x8b') and name.startswith('blobs/')
                            if compressed:
                                spool.write(chunk)
                            if member.size<=JSON_LIMIT:
                                small.extend(chunk)
                        if compressed:
                            spool.seek(0)
                            diff,used=gzip_diff_id(spool,LIMIT-expanded)
                            expanded+=used
                            diff_ids[name]=diff
                    if count!=member.size:
                        raise ValueError('truncated member')
                    value=h.hexdigest()
                    if name.startswith('blobs/') and name.rsplit('/',1)[1]!=value:
                        raise ValueError('blob digest mismatch')
                    members[name]=(value,count)
                    if member.size<=JSON_LIMIT:
                        metadata[name]=bytes(small)
            # Reject nonzero data after the TAR end marker.
            for chunk in iter(lambda:bounded.read(1024*1024),b''):
                if any(chunk):
                    raise ValueError('unexpected trailing data')
            if bounded.count!=uncompressed_size:
                raise ValueError('outer size mismatch')
        checks['members']=True
        manifest=decode(metadata['manifest.json'])
        if type(manifest) is not list or len(manifest)!=1:
            raise ValueError('single image required')
        entry=manifest[0]
        if set(entry)-{'Config','RepoTags','Layers','LayerSources'}:
            raise ValueError('unknown manifest fields')
        if entry.get('RepoTags') not in (None,[]) or entry.get('LayerSources'):
            raise ValueError('tagged or external layer image')
        config_path=entry['Config']
        if not re.fullmatch(BLOB,config_path) or config_path not in members:
            raise ValueError('config identity mismatch')
        layers=entry['Layers']
        if (type(layers) is not list or not layers or len(layers)>128
            or len(set(layers))!=len(layers)
            or any(not re.fullmatch(BLOB,p) or p not in members for p in layers)):
            raise ValueError('invalid layers')
        if 'repositories' in metadata and decode(metadata['repositories'])!={}:
            raise ValueError('repository references forbidden')
        checks['manifest']=True
        config=decode(metadata[config_path])
        cfg=config['config']
        labels=cfg.get('Labels') or {}
        if (config['os']!='linux' or config['architecture']!='amd64'
            or cfg['User']!='10001:10001' or cfg.get('Volumes')
            or labels.get('org.opencontainers.image.revision')!=commit
            or labels.get('com.dsig.image.role')=='test-only'):
            raise ValueError('image configuration rejected')
        checks['config']=True
        # OCI descriptors must refer to this exact config and ordered layers.
        index=decode(metadata['index.json'])
        layout=decode(metadata['oci-layout'])
        if layout!={'imageLayoutVersion':'1.0.0'} or index.get('schemaVersion')!=2:
            raise ValueError('invalid OCI layout')
        descriptors=index['manifests']
        if type(descriptors) is not list or len(descriptors)!=1:
            raise ValueError('ambiguous OCI index')
        desc=descriptors[0]
        def path(d):
            if not re.fullmatch('sha256:'+HEX,d['digest']):
                raise ValueError('invalid descriptor digest')
            p='blobs/sha256/'+d['digest'][7:]
            if (p not in members or type(d['size']) is not int
                or members[p][1]!=d['size'] or d.get('urls')):
                raise ValueError('invalid descriptor')
            return p
        def no_reference(d,*,outer=False):
            annotations=d.get('annotations',{})
            if not isinstance(annotations,dict) or d.get('urls') or d.get('artifactType'):
                raise ValueError('OCI reference forbidden')
            for key,value in annotations.items():
                # Containerd copies distribution-source labels onto the outer
                # descriptor on export. These are not import names or URLs.
                # No name/tag annotation is permitted, even on the outer index.
                if (not outer or not isinstance(value,str) or len(value)>512
                    or not re.fullmatch(r'containerd\.io/distribution\.source\.[a-z0-9][a-z0-9.:-]{0,252}',key)
                    or not re.fullmatch(r'[a-z0-9][a-z0-9._/-]*(?:,[a-z0-9][a-z0-9._/-]*)*',value)):
                    raise ValueError('OCI reference forbidden')
        no_reference(desc,outer=True)
        mp=path(desc)
        chain={mp}
        identities={'sha256:'+members[config_path][0],desc['digest']}
        if desc['mediaType'] in ('application/vnd.oci.image.index.v1+json',
                                 'application/vnd.docker.distribution.manifest.list.v2+json'):
            nested=decode(metadata[mp])
            if nested.get('schemaVersion')!=2 or nested.get('annotations'):
                raise ValueError('invalid nested OCI index')
            children=nested['manifests']
            if type(children) is not list or len(children) not in (1,2):
                raise ValueError('ambiguous nested OCI index')
            if len(children)==2:
                apps=[d for d in children if d.get('platform')=={'os':'linux','architecture':'amd64'}
                      and not d.get('annotations')]
                if len(apps)!=1 or image_id!= 'sha256:'+members[mp][0]:
                    raise ValueError('ambiguous nested OCI index')
                app=apps[0]
                att=next(d for d in children if d is not app)
                if (att.get('platform')!={'os':'unknown','architecture':'unknown'}
                    or att.get('annotations')!={'vnd.docker.reference.type':'attestation-manifest',
                                               'vnd.docker.reference.digest':app['digest']}
                    or att.get('mediaType')!='application/vnd.oci.image.manifest.v1+json'
                    or att.get('artifactType')):
                    raise ValueError('invalid attestation descriptor')
                ap=path(att)
                am=decode(metadata[ap])
                if (am.get('schemaVersion')!=2 or am.get('subject') or am.get('artifactType')
                    or am.get('annotations') or len(am['layers'])!=1):
                    raise ValueError('invalid attestation manifest')
                ac=path(am['config'])
                al=path(am['layers'][0])
                if am['layers'][0]['mediaType']!='application/vnd.in-toto+json':
                    raise ValueError('invalid attestation manifest')
                acfg=decode(metadata[ac])
                if acfg.get('os')!='unknown' or acfg.get('architecture')!='unknown':
                    raise ValueError('invalid attestation config')
                statement=decode(metadata[al])
                if (statement.get('_type') not in ('https://in-toto.io/Statement/v0.1','https://in-toto.io/Statement/v1')
                    or statement.get('predicateType') not in ('https://slsa.dev/provenance/v0.2','https://slsa.dev/provenance/v1')
                    or not isinstance(statement.get('predicate'),dict)
                    or not any(s.get('digest',{}).get('sha256')==app['digest'][7:]
                               for s in statement['subject'])):
                    raise ValueError('invalid attestation statement')
                if len({ap,ac,al})!=3 or {ap,ac,al}&(chain|{config_path,*layers}):
                    raise ValueError('invalid attestation manifest')
                chain.update((ap,ac,al))
                desc=app
            else:
                desc=children[0]
            no_reference(desc)
            mp=path(desc)
            chain.add(mp)
            identities.add(desc['digest'])
        if desc['mediaType'] not in ('application/vnd.oci.image.manifest.v1+json',
                                     'application/vnd.docker.distribution.manifest.v2+json'):
            raise ValueError('unsupported manifest media type')
        if image_id not in identities:
            raise ValueError('Docker identity not bound to OCI chain')
        om=decode(metadata[mp])
        if (om.get('schemaVersion')!=2 or om.get('annotations') or om.get('subject')
                or om.get('artifactType') or path(om['config'])!=config_path):
            raise ValueError('OCI config mismatch')
        if [path(d) for d in om['layers']]!=layers:
            raise ValueError('OCI layer mismatch')
        expected=[]
        for p,d in zip(layers,om['layers']):
            media=d['mediaType']
            if media in ('application/vnd.oci.image.layer.v1.tar+gzip',
                         'application/vnd.docker.image.rootfs.diff.tar.gzip'):
                expected.append(diff_ids[p])
            elif media in ('application/vnd.oci.image.layer.v1.tar',
                           'application/vnd.docker.image.rootfs.diff.tar') and p not in diff_ids:
                expanded+=members[p][1]
                expected.append('sha256:'+members[p][0])
            else:
                raise ValueError('unsupported layer encoding')
        if expanded>LIMIT:
            raise ValueError('expanded layer limit')
        root=config['rootfs']
        if root['type']!='layers' or root['diff_ids']!=expected:
            raise ValueError('layer diff-id mismatch')
        checks['layers']=True
        if {p for p in members if p.startswith('blobs/sha256/')}!={config_path,*chain,*layers}:
            raise ValueError('unreferenced blobs')
        checks['oci_index']=True
        result.update(status='PASS',image_id=image_id,git_commit=commit,
                      layer_count=len(layers),layer_content_verified=True,
                      config_digest='sha256:'+members[config_path][0],
                      manifest_digest='sha256:'+members[mp][0])
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,EOFError,tarfile.TarError,zlib.error) as exc:
        allowed=["unbounded read","outer archive limit","invalid compressed layer","truncated compressed layer","invalid expected identity","duplicate or excessive members","unexpected member","archive payload limit","missing member","member limit","truncated member","blob digest mismatch","unexpected trailing data","outer size mismatch","single image required","unknown manifest fields","tagged or external layer image","config identity mismatch","invalid layers","repository references forbidden","image configuration rejected","invalid OCI layout","ambiguous OCI index","invalid descriptor digest","invalid descriptor","OCI reference forbidden","invalid nested OCI index","ambiguous nested OCI index","unsupported manifest media type","Docker identity not bound to OCI chain","OCI config mismatch","OCI layer mismatch","unsupported layer encoding","expanded layer limit","layer diff-id mismatch","unreferenced blobs","invalid attestation descriptor","invalid attestation manifest","invalid attestation config","invalid attestation statement"]
        result['failure_reason']=str(exc) if type(exc) is ValueError and str(exc) in allowed else 'invalid_archive_data'
    return result
