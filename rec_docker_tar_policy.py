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

from rec_registry_reader import decode

LIMIT=1024*1024*1024
JSON_LIMIT=1024*1024
HEX=r'[0-9a-f]{64}'
BLOB=r'blobs/sha256/'+HEX
META={'manifest.json','index.json','oci-layout','repositories'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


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
        with gzip.GzipFile(fileobj=stream,mode='rb') as gz:
            with tarfile.open(fileobj=gz,mode='r|') as tar:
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
                    with source:
                        for chunk in iter(lambda:source.read(1024*1024),b''):
                            count+=len(chunk)
                            if count>member.size:
                                raise ValueError('member limit')
                            h.update(chunk)
                            if member.size<=JSON_LIMIT:
                                small.extend(chunk)
                    if count!=member.size:
                        raise ValueError('truncated member')
                    value=h.hexdigest()
                    if name.startswith('blobs/') and name.rsplit('/',1)[1]!=value:
                        raise ValueError('blob digest mismatch')
                    members[name]=(value,count)
                    if member.size<=JSON_LIMIT:
                        metadata[name]=bytes(small)
            # Reject nonzero data after the TAR end marker.
            for chunk in iter(lambda:gz.read(1024*1024),b''):
                if any(chunk):
                    raise ValueError('unexpected trailing data')
        checks['members']=True
        manifest=decode(metadata['manifest.json'])
        if type(manifest) is not list or len(manifest)!=1:
            raise ValueError('single image required')
        entry=manifest[0]
        if set(entry)-{'Config','RepoTags','Layers','LayerSources'}:
            raise ValueError('unknown manifest fields')
        if entry.get('RepoTags') not in (None,[]) or entry.get('LayerSources'):
            raise ValueError('tagged or external layer image')
        config_path='blobs/sha256/'+image_id[7:]
        if entry['Config']!=config_path or config_path not in members:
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
        if desc.get('annotations') or desc.get('urls') or desc.get('artifactType'):
            raise ValueError('OCI reference forbidden')
        def path(d):
            if not re.fullmatch('sha256:'+HEX,d['digest']):
                raise ValueError('invalid descriptor digest')
            p='blobs/sha256/'+d['digest'][7:]
            if (p not in members or type(d['size']) is not int
                or members[p][1]!=d['size'] or d.get('urls')):
                raise ValueError('invalid descriptor')
            return p
        mp=path(desc)
        om=decode(metadata[mp])
        if om.get('schemaVersion')!=2 or path(om['config'])!=config_path:
            raise ValueError('OCI config mismatch')
        if [path(d) for d in om['layers']]!=layers:
            raise ValueError('OCI layer mismatch')
        # Only raw uncompressed OCI layers are accepted here; compressed
        # layers require a separate bounded diff-id verification path.
        if any(d['mediaType'] not in ('application/vnd.oci.image.layer.v1.tar',
                  'application/vnd.docker.image.rootfs.diff.tar') for d in om['layers']):
            raise ValueError('unsupported compressed layer')
        root=config['rootfs']
        if root['type']!='layers' or root['diff_ids']!=['sha256:'+members[p][0] for p in layers]:
            raise ValueError('layer diff-id mismatch')
        checks['layers']=True
        if {p for p in members if p.startswith('blobs/sha256/')}!={config_path,mp,*layers}:
            raise ValueError('unreferenced blobs')
        checks['oci_index']=True
        result.update(status='PASS',image_id=image_id,git_commit=commit,
                      layer_count=len(layers),layer_content_verified=True)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,EOFError,tarfile.TarError):
        pass
    return result
