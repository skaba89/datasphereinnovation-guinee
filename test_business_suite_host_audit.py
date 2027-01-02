"""Tests execute without Docker, networking or privileged access."""
import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('host_audit', Path(__file__).with_name('scripts') / 'business-suite-host-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class AuditTests(unittest.TestCase):
    def test_memory(self):
        result = audit.memory_summary('MemTotal: 1048576 kB\nMemAvailable: 524288 kB\n'
                                      'SwapTotal: 1024 kB\nSwapFree: 0 kB\n')
        self.assertEqual(result, {'total_mib': 1024, 'available_mib': 512,
                                  'swap_used_mib': 1, 'swap_total_mib': 1})

    def test_bad_memory_is_unavailable_without_error_detail(self):
        self.assertEqual(audit.observed(lambda: audit.memory_summary('unexpected private text')),
                         {'status': 'UNAVAILABLE', 'metrics': {}})

    def test_container_aggregate_only(self):
        result = audit.container_summary('running|Up 3 hours (healthy)\nrunning|Up 1 hour (unhealthy)\nexited|Exited')
        self.assertEqual(result, {'total': 3, 'running': 2, 'not_running': 1, 'unhealthy': 1})

    def test_unknown_docker_status_fails_closed(self):
        self.assertEqual(audit.observed(lambda: audit.container_summary('private-name|detail'))['status'],
                         'UNAVAILABLE')

    def test_docker_off_by_default(self):
        with patch.object(audit, 'docker_summary', side_effect=AssertionError('unexpected call')):
            result = audit.collect()
        self.assertFalse(result['environment_verified'])
        self.assertFalse(result['production_authorized'])
        self.assertEqual(result['containers']['status'], 'NOT_REQUESTED')
        self.assertNotIn('private-name', json.dumps(result))

    def test_command_error_is_redacted(self):
        def probe():
            raise OSError('private diagnostic details')
        self.assertEqual(audit.observed(probe), {'status': 'UNAVAILABLE', 'metrics': {}})


if __name__ == '__main__':
    unittest.main()
