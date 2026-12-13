import io
import json
from pathlib import Path
import smtplib
import uuid
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError, URLError
from email.parser import BytesParser
from email import policy
from django.conf import settings
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, Client
from .configuration import load_config, channel_config, ConfigurationError
from .forms import NotificationForm
from .journal import recent, record
from .senders import send_email, send_telegram, SendError, safe_filename

SMTP = {'host': 'smtp.example.com', 'port': 587, 'security': 'starttls',
        'username': 'demo@example.com', 'password': 'TEST_ONLY_SECRET', 'from_email': 'demo@example.com'}
TELEGRAM = {'bot_token': '123456:TEST_ONLY_TOKEN'}


def form_data(**kwargs):
    result = {'channel': 'email', 'recipient': 'student@example.com', 'subject': 'Проверка', 'body': 'Учебное уведомление'}
    result.update(kwargs)
    return result


class FormTests(SimpleTestCase):
    def test_valid_email(self):
        self.assertTrue(NotificationForm(form_data()).is_valid())

    def test_email_validation(self):
        for changes, field in [({'recipient': 'bad'}, 'recipient'), ({'subject': ''}, 'subject'),
                               ({'subject': 'x\r\nBcc: other@example.com'}, 'subject'),
                               ({'body': '   '}, 'body'), ({'channel': 'sms'}, 'channel')]:
            with self.subTest(changes=changes):
                form = NotificationForm(form_data(**changes))
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

    def test_telegram_recipients(self):
        for recipient in ['123456789', '-1001234567890', '@my_channel']:
            with self.subTest(recipient=recipient):
                self.assertTrue(NotificationForm(form_data(channel='telegram', recipient=recipient, subject='')).is_valid())
        self.assertFalse(NotificationForm(form_data(channel='telegram', recipient='https://t.me/person')).is_valid())

    def test_telegram_text_limit(self):
        self.assertTrue(NotificationForm(form_data(channel='telegram', recipient='123', body='x'*4096)).is_valid())
        self.assertFalse(NotificationForm(form_data(channel='telegram', recipient='123', body='x'*4097)).is_valid())

    def test_telegram_caption_limit(self):
        for length, expected in [(1024, True), (1025, False)]:
            form = NotificationForm(form_data(channel='telegram', recipient='123', body='x'*length),
                                    {'attachment': SimpleUploadedFile('a.txt', b'hello')})
            self.assertEqual(form.is_valid(), expected)

    def test_oversize_file(self):
        with self.settings(MAX_ATTACHMENT_BYTES=4):
            form = NotificationForm(form_data(), {'attachment': SimpleUploadedFile('x.bin', b'12345')})
            self.assertFalse(form.is_valid())
            self.assertIn('attachment', form.errors)


class AdapterTests(SimpleTestCase):
    def test_email_mime_and_attachment(self):
        connection = mail.get_connection('django.core.mail.backends.locmem.EmailBackend')
        file = SimpleUploadedFile('данные.txt', 'Файл'.encode('utf-8'))
        with patch('notifications.senders.get_connection', return_value=connection) as factory:
            detail = send_email(form_data(attachment=file), SMTP, 20)
        self.assertIn('принял', detail)
        self.assertEqual(mail.outbox[-1].to, ['student@example.com'])
        mime = mail.outbox[-1].message()
        self.assertEqual(mime.get_payload()[1].get_filename(), 'данные.txt')
        self.assertEqual(mime.get_payload()[1].get_payload(decode=True), 'Файл'.encode())
        self.assertTrue(factory.call_args.kwargs['use_tls'])
        self.assertFalse(factory.call_args.kwargs['use_ssl'])

    def test_smtp_ssl(self):
        with patch('notifications.senders.get_connection') as factory:
            factory.return_value.send_messages.return_value = 1
            send_email(form_data(), {**SMTP, 'security': 'ssl', 'port': 465}, 15)
            self.assertTrue(factory.call_args.kwargs['use_ssl'])
            self.assertFalse(factory.call_args.kwargs['use_tls'])

    def test_smtp_auth_error_hides_secret(self):
        with patch('notifications.senders.EmailMessage.send', side_effect=smtplib.SMTPAuthenticationError(535, b'TEST_ONLY_SECRET')):
            with self.assertRaises(SendError) as caught:
                send_email(form_data(), SMTP, 20)
        self.assertNotIn('TEST_ONLY_SECRET', str(caught.exception))
        self.assertFalse(caught.exception.uncertain)

    def test_smtp_timeout_is_uncertain(self):
        with patch('notifications.senders.EmailMessage.send', side_effect=TimeoutError()):
            with self.assertRaises(SendError) as caught:
                send_email(form_data(), SMTP, 20)
        self.assertTrue(caught.exception.uncertain)

    def test_telegram_text(self):
        with patch('notifications.senders.request.urlopen', return_value=io.BytesIO(b'{"ok":true,"result":{"message_id":17}}')) as call:
            send_telegram(form_data(channel='telegram', recipient='123'), TELEGRAM, 20)
        req = call.call_args.args[0]
        self.assertTrue(req.full_url.endswith('/sendMessage'))
        self.assertIn(b'chat_id=123', req.data)
        self.assertEqual(call.call_args.kwargs['timeout'], 20)

    def test_telegram_document(self):
        data = form_data(channel='telegram', recipient='123', attachment=SimpleUploadedFile('отчёт.txt', b'file-data'))
        with patch('notifications.senders.request.urlopen', return_value=io.BytesIO(b'{"ok":true,"result":{"message_id":18}}')) as call:
            send_telegram(data, TELEGRAM, 20)
        req = call.call_args.args[0]
        self.assertTrue(req.full_url.endswith('/sendDocument'))
        mime = BytesParser(policy=policy.default).parsebytes(('Content-Type: '+req.get_header('Content-type')+'\r\n\r\n').encode()+req.data)
        parts = list(mime.iter_parts())
        self.assertEqual(parts[0].get_payload(decode=True), b'123')
        self.assertEqual(parts[1].get_payload(decode=True).decode(), data['body'])
        self.assertEqual(parts[2].get_filename(), 'отчёт.txt')
        self.assertEqual(parts[2].get_payload(decode=True), b'file-data')

    def test_telegram_http_errors(self):
        for code in [400, 401, 403, 429, 500]:
            with self.subTest(code=code), patch('notifications.senders.request.urlopen', side_effect=HTTPError('secret-token-url', code, 'TEST_ONLY_TOKEN', {}, None)):
                with self.assertRaises(SendError) as caught:
                    send_telegram(form_data(), TELEGRAM, 20)
                self.assertNotIn('TEST_ONLY_TOKEN', str(caught.exception))
                self.assertEqual(caught.exception.uncertain, code >= 500)

    def test_telegram_timeout(self):
        with patch('notifications.senders.request.urlopen', side_effect=URLError('token')):
            with self.assertRaises(SendError) as caught:
                send_telegram(form_data(), TELEGRAM, 20)
        self.assertTrue(caught.exception.uncertain)

    def test_telegram_bad_responses(self):
        for response in [b'broken', b'{"ok":false}', b'{"ok":true,"result":{}}']:
            with self.subTest(response=response), patch('notifications.senders.request.urlopen', return_value=io.BytesIO(response)):
                with self.assertRaises(SendError):
                    send_telegram(form_data(), TELEGRAM, 20)

    def test_filename_header_sanitization(self):
        self.assertEqual(safe_filename('../foo\\a\r\n".txt'), 'a___.txt')


class ApplicationTests(SimpleTestCase):
    def setUp(self):
        root = settings.RUNTIME_DIR / ('test-' + uuid.uuid4().hex)
        root.mkdir()
        def cleanup():
            for file in root.iterdir():
                file.unlink()
            root.rmdir()
        self.addCleanup(cleanup)
        self.overrides = self.settings(LOG_PATH=root/'log.jsonl', CONNECTION_CONFIG=root/'config.json')
        self.overrides.enable()
        self.addCleanup(self.overrides.disable)

    def test_pages_without_database(self):
        for url in ['/', '/history/', '/setup/']:
            self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(settings.DATABASES['default']['ENGINE'], 'django.db.backends.dummy')

    def test_success_redirect_and_persistent_journal(self):
        with patch('notifications.views.send_notification', return_value='Принято тестовым сервисом.') as send:
            response = self.client.post('/', form_data(), follow=True)
            self.assertContains(response, 'Принято тестовым сервисом.')
            self.client.get('/')
            self.assertEqual(send.call_count, 1)
        rows, warning = recent()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['status'], 'accepted')
        self.assertEqual(len(settings.LOG_PATH.read_text(encoding='utf-8').splitlines()), 2)
        self.assertContains(Client().get('/history/'), 'student@example.com')
        self.assertNotIn(form_data()['body'], settings.LOG_PATH.read_text(encoding='utf-8'))

    def test_missing_configuration_logged(self):
        response = self.client.post('/', form_data())
        self.assertContains(response, 'Создайте config.local.json')
        self.assertEqual(recent()[0][0]['status'], 'failed')

    def test_invalid_form_never_sends(self):
        with patch('notifications.views.send_notification') as send:
            self.client.post('/', form_data(recipient='bad'))
            send.assert_not_called()
        self.assertEqual(recent()[0][0]['status'], 'invalid')

    def test_unknown_result_logged(self):
        with patch('notifications.views.send_notification', side_effect=SendError('Тайм-аут', uncertain=True)):
            self.client.post('/', form_data())
        self.assertEqual(recent()[0][0]['status'], 'unknown')

    def test_log_failure_prevents_sending(self):
        with patch('notifications.views.record', side_effect=OSError()), patch('notifications.views.send_notification') as send:
            self.assertContains(self.client.post('/', form_data()), 'Отправка не выполнялась')
            send.assert_not_called()

    def test_result_log_failure_keeps_acceptance(self):
        with patch('notifications.views.record', side_effect=[None, OSError()]), patch('notifications.views.send_notification', return_value='Принято сервисом.'):
            response = self.client.post('/', form_data(), follow=True)
        self.assertContains(response, 'Принято сервисом.')
        self.assertContains(response, 'Итог не записан')

    def test_csrf_required(self):
        self.assertEqual(Client(enforce_csrf_checks=True).post('/', form_data()).status_code, 403)

    def test_html_escaped_in_history(self):
        record('x', 'email', '<script>alert(1)</script>', 'failed', '<b>bad</b>')
        response = self.client.get('/history/')
        self.assertContains(response, '&lt;script&gt;')
        self.assertNotContains(response, '<script>alert')

    def test_damaged_journal_and_pending_attempt(self):
        record('a', 'telegram', '123', 'started', 'Начало')
        with settings.LOG_PATH.open('a', encoding='utf-8') as stream:
            stream.write('invalid-json\n')
        rows, warning = recent()
        self.assertEqual(rows[0]['status'], 'started')
        self.assertIn('повреждённые', warning)

    def test_config_error_does_not_expose_values(self):
        settings.CONNECTION_CONFIG.write_text('{"password":"PRIVATE"', encoding='utf-8')
        with self.assertRaises(ConfigurationError) as caught:
            load_config()
        self.assertNotIn('PRIVATE', str(caught.exception))

    def test_config_validation(self):
        for section in [{}, {**SMTP, 'port': 0}, {**SMTP, 'security': 'plain'}, {**SMTP, 'from_email': 'invalid'}]:
            with self.subTest(section=section), self.assertRaises(ConfigurationError):
                channel_config('email', {'smtp': section})
