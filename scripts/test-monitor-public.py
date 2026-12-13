import importlib.util
from pathlib import Path
import unittest
from unittest.mock import MagicMock

spec = importlib.util.spec_from_file_location('monitor', Path(__file__).with_name('monitor-public.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
alert_spec = importlib.util.spec_from_file_location('alert', Path(__file__).with_name('notify-public.py'))
alert = importlib.util.module_from_spec(alert_spec)
alert_spec.loader.exec_module(alert)

class MonitorTests(unittest.TestCase):
    def test_alert(self):
        env = {'DSIG_PUBLIC_ALERT_'+k:v for k,v in {'SMTP_HOST':'smtp.example.org','FROM':'a@example.org','TO':'b@example.org','SMTP_USER':'fixture','SMTP_PASSWORD':'fixture'}.items()}
        factory = MagicMock()
        smtp = factory.return_value.__enter__.return_value
        smtp.send_message.return_value = {}
        alert.notify(env,factory)
        smtp.login.assert_called_once_with('fixture','fixture')
        self.assertNotIn('fixture',smtp.send_message.call_args.args[0].get_content())
        smtp.send_message.return_value = {'b@example.org':'rejected'}
        with self.assertRaises(ValueError): alert.notify(env,factory)
        with self.assertRaises(KeyError): alert.notify({},factory)

    def test_probes(self):
        bodies = {'/healthz':'ok','/':'rel="canonical" href="https://dsig-consulting.com/" content="index,follow,max-image-preview:large"','/robots.txt':'Sitemap: https://dsig-consulting.com/sitemap.xml','/sitemap.xml':'https://dsig-consulting.com/en.html'}
        def good(path): return 200, bodies[path], 30*86400, 100, ''
        self.assertEqual(module.monitor(good, now=0)['status'],'PASS')
        for status, expiry, elapsed, robots in [(503,30,100,''),(200,20,100,''),(200,30,5001,''),(200,30,100,'noindex')]:
            with self.subTest(status=status,expiry=expiry,elapsed=elapsed,robots=robots):
                self.assertEqual(module.monitor(lambda p:(status,bodies[p],expiry*86400,elapsed,robots), now=0)['status'],'FAIL')
        def offline(path): raise OSError('offline')
        self.assertEqual(module.monitor(offline, now=0)['status'],'FAIL')
        self.assertEqual(module.monitor(lambda p:(200,'wrong',30*86400,100,''),now=0)['status'],'FAIL')

    def test_retired_blog_contract(self):
        bodies = {'/healthz':'ok',
                  '/':'rel="canonical" href="https://dsig-consulting.com/" content="index,follow,max-image-preview:large"',
                  '/en.html':'<nav>Services</nav>',
                  '/robots.txt':'Sitemap: https://dsig-consulting.com/sitemap.xml',
                  '/sitemap.xml':'https://dsig-consulting.com/en.html',
                  '/blog.html':'Not found', '/blog-en.html':'Not found'}
        def fixture(path):
            return (301 if path.startswith('/blog') else 200, bodies[path], 30*86400, 100, '')
        self.assertEqual(module.monitor(fixture, now=0, without_blog=True)['status'], 'PASS')
        for path, body in [('/', '<a href="/blog.html">Blog</a>'),
                           ('/en.html', '<a href="/blog-en.html">Blog</a>'),
                           ('/sitemap.xml', 'https://dsig-consulting.com/blog-en.html')]:
            def bad(p):
                status, text, expiry, elapsed, robots = fixture(p)
                return status, text + body if p == path else text, expiry, elapsed, robots
            self.assertEqual(module.monitor(bad, now=0, without_blog=True)['status'], 'FAIL')
        for status in (200, 302, 404, 503):
            def bad_route(p):
                original = fixture(p)
                return (status, *original[1:]) if p == '/blog.html' else original
            self.assertEqual(module.monitor(bad_route, now=0, without_blog=True)['status'], 'FAIL')
        self.assertEqual(module.monitor(fixture, now=0)['status'], 'PASS')

if __name__ == '__main__': unittest.main()
