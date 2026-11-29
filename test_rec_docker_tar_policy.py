import gzip
import hashlib
import io
import json
import tarfile
import unittest
from rec_docker_tar_policy import inspect


class DockerTarPolicyTests(unittest.TestCase):
    def setUp(self):
        self.commit='a'*40
        self.layer=b'layer fixture'
        self.tags=None
        self.extra=[]
        self.bad_diff=False
        self.compressed=False
        self.invalid_gzip=False
        self.identity_mode='config'
        self.attestation=False
        self.bad_attestation=False
        self.outer_annotations={}

    def archive(self):
        def blob(raw):
            return 'blobs/sha256/'+hashlib.sha256(raw).hexdigest(),raw
        lp,layer=blob(gzip.compress(self.layer) if self.compressed and not self.invalid_gzip else self.layer)
        cfg=dict(os='linux',architecture='amd64',config=dict(User='10001:10001',
            Labels={'org.opencontainers.image.revision':self.commit}),
            rootfs=dict(type='layers',diff_ids=['sha256:'+('0'*64 if self.bad_diff else hashlib.sha256(self.layer).hexdigest())]))
        cp,config=blob(json.dumps(cfg).encode())
        self.image='sha256:'+cp.split('/')[-1]
        def desc(p,raw,kind):
            return dict(digest='sha256:'+p.split('/')[-1],size=len(raw),mediaType=kind)
        om=dict(schemaVersion=2,config=desc(cp,config,'application/vnd.oci.image.config.v1+json'),
            layers=[desc(lp,layer,'application/vnd.oci.image.layer.v1.tar'+('+gzip' if self.compressed else ''))])
        mp,manifest=blob(json.dumps(om).encode())
        top=desc(mp,manifest,'application/vnd.oci.image.manifest.v1+json')
        nested=[]
        if self.identity_mode=='index':
            children=[top]
            if self.attestation:
                top['platform']={'os':'linux','architecture':'amd64'}
                ap,ar=blob(json.dumps(dict(os='unknown',architecture='unknown')).encode())
                sp,sr=blob(json.dumps(dict(_type='https://in-toto.io/Statement/v0.1',
                    predicateType='https://slsa.dev/provenance/v0.2',predicate={},
                    subject=[{'digest':{'sha256':'0'*64 if self.bad_attestation else top['digest'][7:]}}])).encode())
                xp,xr=blob(json.dumps(dict(schemaVersion=2,config=desc(ap,ar,'application/vnd.oci.image.config.v1+json'),
                    layers=[desc(sp,sr,'application/vnd.in-toto+json')])).encode())
                att=desc(xp,xr,'application/vnd.oci.image.manifest.v1+json')
                att.update(platform={'os':'unknown','architecture':'unknown'},annotations={
                    'vnd.docker.reference.type':'attestation-manifest','vnd.docker.reference.digest':top['digest']})
                children.append(att)
                nested.extend([(ap,ar),(sp,sr),(xp,xr)])
            ip,idx=blob(json.dumps(dict(schemaVersion=2,manifests=children)).encode())
            nested.append((ip,idx))
            top=desc(ip,idx,'application/vnd.oci.image.index.v1+json')
            self.image=top['digest']
        elif self.identity_mode=='manifest':
            self.image=top['digest']
        elif self.identity_mode=='wrong':
            self.image='sha256:'+'0'*64
        if self.outer_annotations:
            top['annotations']=self.outer_annotations
        entries=nested+[(lp,layer),(cp,config),(mp,manifest),
            ('manifest.json',json.dumps([dict(Config=cp,RepoTags=self.tags,Layers=[lp])]).encode()),
            ('index.json',json.dumps(dict(schemaVersion=2,manifests=[top])).encode()),
            ('oci-layout',b'{"imageLayoutVersion":"1.0.0"}')]+self.extra
        out=io.BytesIO()
        with tarfile.open(fileobj=out,mode='w') as tar:
            for name,raw in entries:
                info=tarfile.TarInfo(name)
                info.size=len(raw)
                tar.addfile(info,io.BytesIO(raw))
        return out.getvalue()

    def check(self):
        raw=self.archive()
        return inspect(io.BytesIO(gzip.compress(raw)),image_id=self.image,commit=self.commit,
                       uncompressed_size=len(raw))

    def test_nominal_no_load(self):
        r=self.check()
        self.assertEqual(r['status'],'PASS')
        self.assertTrue(r['layer_content_verified'])
        self.assertFalse(r['image_loaded'])
        self.assertFalse(r['operational_permit'])

    def test_tag_refused(self):
        self.tags=['dsig:historical']
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_wrong_diff_id(self):
        self.bad_diff=True
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_compressed_layers_verified(self):
        self.compressed=True
        self.assertEqual(self.check()['status'],'PASS')

    def test_false_gzip_descriptor(self):
        self.compressed=True
        self.invalid_gzip=True
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_compressed_wrong_diff_id(self):
        self.compressed=True
        self.bad_diff=True
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_outer_size_limit(self):
        raw=self.archive()
        self.assertEqual(inspect(io.BytesIO(gzip.compress(raw)),image_id=self.image,
            commit=self.commit,uncompressed_size=len(raw)-1)['status'],'BLOCKED')

    def test_path_traversal(self):
        self.extra=[('../unexpected',b'x')]
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_duplicate_manifest(self):
        self.extra=[('manifest.json',b'[]')]
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_unreferenced_blob(self):
        self.extra=[('blobs/sha256/'+hashlib.sha256(b'extra').hexdigest(),b'extra')]
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_wrong_blob_digest(self):
        self.extra=[('blobs/sha256/'+'0'*64,b'extra')]
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_manifest_identity(self):
        self.identity_mode='manifest'
        self.assertEqual(self.check()['status'],'PASS')

    def test_nested_index_identity(self):
        self.identity_mode='index'
        self.compressed=True
        self.assertEqual(self.check()['status'],'PASS')

    def test_unbound_identity(self):
        self.identity_mode='wrong'
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_attestation_bound_to_application(self):
        self.identity_mode='index'
        self.attestation=True
        self.assertEqual(self.check()['status'],'PASS')

    def test_attestation_wrong_subject(self):
        self.identity_mode='index'
        self.attestation=True
        self.bad_attestation=True
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_containerd_outer_distribution_metadata(self):
        self.outer_annotations={'containerd.io/distribution.source.docker.io':'library/example'}
        self.assertEqual(self.check()['status'],'PASS')

    def test_outer_name_annotations_remain_forbidden(self):
        for key in ('io.containerd.image.name','org.opencontainers.image.ref.name'):
            with self.subTest(key=key):
                self.outer_annotations={key:'dsig:historical'}
                self.assertEqual(self.check()['status'],'BLOCKED')

    def test_outer_distribution_url_rejected(self):
        self.outer_annotations={'containerd.io/distribution.source.docker.io':'https://example.org/repo'}
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_unknown_outer_annotation_rejected(self):
        self.outer_annotations={'unknown.annotation':'value'}
        self.assertEqual(self.check()['status'],'BLOCKED')
