import json
import ssl
import unittest
from unittest.mock import Mock

from rec_telegram_transport import send, HOST, MAX_RESPONSE


class TelegramTransportTests(unittest.TestCase):
    def setUp(self):
        self.token='123456:abcdefghijklmnopqrstuvwxyz123456'
        self.chat='-12345'
        self.message='DSIG REC: INCIDENT - runtime:health'
        self.connection=Mock()
        self.factory=Mock(return_value=self.connection)
        self.response=self.connection.getresponse.return_value
        self.response.status=200
        self.response.read.return_value=json.dumps(dict(ok=True,result=dict(
            message_id=42,chat=dict(id=-12345)))).encode()

    def deliver(self):
        return send(self.token,self.chat,self.message,connection_factory=self.factory)

    def test_success(self):
        self.assertIs(self.deliver(),True)
        args,kwargs=self.factory.call_args
        self.assertEqual(args,(HOST,443))
        self.assertEqual(kwargs['timeout'],10)
        self.assertEqual(kwargs['context'].verify_mode,ssl.CERT_REQUIRED)
        self.assertTrue(kwargs['context'].check_hostname)
        args,kwargs=self.connection.request.call_args
        self.assertEqual(args,('POST','/bot'+self.token+'/sendMessage'))
        self.assertEqual(json.loads(kwargs['body'])['chat_id'],self.chat)
        self.connection.close.assert_called_once()

    def test_http_error(self):
        self.response.status=429
        self.assertFalse(self.deliver())
        self.connection.close.assert_called_once()

    def test_no_redirect(self):
        self.response.status=302
        self.assertFalse(self.deliver())
        self.factory.assert_called_once()

    def test_api_rejection(self):
        self.response.read.return_value=b'{"ok":false}'
        self.assertFalse(self.deliver())

    def test_wrong_chat(self):
        self.response.read.return_value=b'{"ok":true,"result":{"message_id":42,"chat":{"id":12345}}}'
        self.assertFalse(self.deliver())

    def test_invalid_message_id(self):
        self.response.read.return_value=b'{"ok":true,"result":{"message_id":true,"chat":{"id":-12345}}}'
        self.assertFalse(self.deliver())

    def test_missing_result(self):
        self.response.read.return_value=b'{"ok":true}'
        self.assertFalse(self.deliver())

    def test_oversized_response(self):
        self.response.read.return_value=b'x'*(MAX_RESPONSE+1)
        self.assertFalse(self.deliver())
        self.response.read.assert_called_once_with(MAX_RESPONSE+1)

    def test_invalid_json(self):
        self.response.read.return_value=b'not json'
        self.assertFalse(self.deliver())

    def test_timeout(self):
        self.connection.request.side_effect=TimeoutError('private token')
        self.assertFalse(self.deliver())
        self.connection.close.assert_called_once()

    def test_bad_token(self):
        self.token='invalid/path'
        self.assertFalse(self.deliver())
        self.factory.assert_not_called()

    def test_bad_chat(self):
        self.chat='@other'
        self.assertFalse(self.deliver())
        self.factory.assert_not_called()

    def test_wrong_scope(self):
        self.message='DSIG PROD: test'
        self.assertFalse(self.deliver())
        self.factory.assert_not_called()
