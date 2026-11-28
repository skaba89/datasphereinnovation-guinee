import unittest
from unittest.mock import Mock

from rec_promotion_evidence_binding import capture,revalidate,FLAGS


class PromotionEvidenceBindingTests(unittest.TestCase):
    def setUp(self):
        self.registry=Mock()
        self.source='a'*40
        self.target='b'*40
        self.pointer=dict(active_release=self.source)
        self.raw=b'pointer'
        self.before=dict(release_id=self.source)
        self.after=dict(release_id=self.target)
        self.registry.active.side_effect=lambda:(self.pointer,self.raw)
        self.registry.release.side_effect=lambda revision: (
            (dict(self.before),b'before') if revision==self.source else (dict(self.after),b'after'))
        self.registry.simulate.return_value=dict(status='PASS',mode='simulation')
        self.qualification=b'{"qualification":1}'
        self.ci=b'{"ci":1}'
        self.image=dict(status='PASS')

    def capture(self):
        result=capture(self.registry,self.target,self.qualification,self.ci,self.image)
        for key in FLAGS:
            self.assertIs(result[key],False)
        return result

    def review(self,expected):
        return revalidate(self.registry,self.target,self.qualification,self.ci,self.image,
                          expected_sha256=expected)

    def test_stable(self):
        result=self.capture()
        self.assertEqual(self.review(result['binding_sha256']),result)

    def test_changed_pointer_bytes(self):
        expected=self.capture()['binding_sha256']
        self.raw=b'changed'
        self.assertEqual(self.review(expected)['status'],'BLOCKED')

    def test_changed_manifest(self):
        expected=self.capture()['binding_sha256']
        self.after['new']='change'
        self.assertEqual(self.review(expected)['status'],'BLOCKED')

    def test_changed_qualification(self):
        expected=self.capture()['binding_sha256']
        self.qualification=b'{"qualification":2}'
        self.assertEqual(self.review(expected)['status'],'BLOCKED')

    def test_changed_ci(self):
        expected=self.capture()['binding_sha256']
        self.ci=b'{"ci":2}'
        self.assertEqual(self.review(expected)['status'],'BLOCKED')

    def test_changed_image_report(self):
        expected=self.capture()['binding_sha256']
        self.image['changed']=True
        self.assertEqual(self.review(expected)['status'],'BLOCKED')

    def test_failed_plan(self):
        self.registry.simulate.return_value=dict(status='FAIL')
        self.assertEqual(self.review('x')['status'],'BLOCKED')

    def test_duplicate_json(self):
        self.ci=b'{"ci":1,"ci":2}'
        self.assertEqual(self.review('x')['status'],'BLOCKED')

    def test_pointer_changes_during_capture(self):
        self.registry.active.side_effect=[(self.pointer,b'first'),(self.pointer,b'second')]
        self.assertEqual(self.review('x')['status'],'BLOCKED')

    def test_no_sensitive_values_returned(self):
        self.before['secret']='synthetic-secret'
        self.image['secret']='synthetic-secret'
        self.assertNotIn('synthetic-secret',str(self.capture()))
