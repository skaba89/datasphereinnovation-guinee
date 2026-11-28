import configparser
import unittest
from pathlib import Path


class DynamicMonitorUnitTests(unittest.TestCase):
    def read_unit(self,name):
        parser=configparser.ConfigParser(interpolation=None,strict=False)
        parser.optionxform=str
        path=Path(__file__).resolve().parent/'deploy'/'systemd'/name
        self.assertEqual(parser.read(path),[str(path)])
        return parser

    def test_dry_run_default(self):
        service=self.read_unit('dsig-rec-dynamic-monitor.service')['Service']
        self.assertIn('from rec_monitor_cycle import main',service['ExecStart'])
        self.assertNotIn('--notify',service['ExecStart'])
        self.assertIn('-I -B',service['ExecStart'])

    def test_hardening(self):
        service=self.read_unit('dsig-rec-dynamic-monitor.service')['Service']
        self.assertEqual(service['ProtectSystem'],'strict')
        self.assertEqual(service['NoNewPrivileges'],'yes')
        self.assertEqual(service['RestrictAddressFamilies'],'AF_UNIX AF_NETLINK')
        self.assertEqual(service['ReadWritePaths'],'/run/dsig-deployment/global.lock')
        self.assertEqual(service['UMask'],'0077')

    def test_deferred_exit(self):
        service=self.read_unit('dsig-rec-dynamic-monitor.service')['Service']
        self.assertEqual(service['SuccessExitStatus'],'75')
        self.assertEqual(service['Type'],'oneshot')

    def test_distinct_timer(self):
        timer=self.read_unit('dsig-rec-dynamic-monitor.timer')
        self.assertEqual(timer['Timer']['Unit'],'dsig-rec-dynamic-monitor.service')
        self.assertEqual(timer['Timer']['OnUnitInactiveSec'],'60s')
        self.assertEqual(timer['Install']['WantedBy'],'timers.target')
