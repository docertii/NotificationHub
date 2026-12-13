"""Two adapters. No database and no messages or credentials in exception text."""
import json
import mimetypes
import re
import smtplib
import ssl
import uuid
from urllib import error, parse, request
from django.core.mail import EmailMessage, get_connection
from .configuration import load_config, channel_config


class SendError(Exception):
    def __init__(self, message, uncertain=False):
        super().__init__(message)
        self.uncertain = uncertain


def safe_filename(name):
    name = name.replace('\\', '/').rsplit('/', 1)[-1]
    return re.sub(r'[\x00-\x1f\x7f"\\]', '_', name)[:150] or 'attachment.bin'


def send_email(data, smtp, timeout):
    connection = get_connection(
        'django.core.mail.backends.smtp.EmailBackend',
        host=smtp['host'], port=smtp['port'], username=smtp['username'],
        password=smtp['password'], use_tls=smtp['security'] == 'starttls',
        use_ssl=smtp['security'] == 'ssl', timeout=timeout, fail_silently=False)
    message = EmailMessage(subject=data['subject'], body=data['body'],
                           from_email=smtp['from_email'], to=[data['recipient']],
                           connection=connection)
    file = data.get('attachment')
    if file:
        name = safe_filename(file.name)
        message.attach(name, file.read(), mimetypes.guess_type(name)[0] or 'application/octet-stream')
    try:
        if message.send() != 1:
            raise SendError('SMTP-сервер не подтвердил приём письма.', uncertain=True)
    except smtplib.SMTPAuthenticationError:
        raise SendError('SMTP отклонил авторизацию. Проверьте логин и пароль приложения.') from None
    except smtplib.SMTPRecipientsRefused:
        raise SendError('SMTP-сервер отклонил адрес получателя.') from None
    except (smtplib.SMTPResponseException, smtplib.SMTPNotSupportedError):
        raise SendError('SMTP-сервер отклонил запрос. Проверьте параметры и ограничения сервиса.') from None
    except ssl.SSLError:
        raise SendError('Не удалось установить защищённое соединение с SMTP-сервером.') from None
    except (OSError, smtplib.SMTPException):
        raise SendError('Ответ SMTP не получен. Перед повтором проверьте почту: письмо могло быть принято.', uncertain=True) from None
    return 'SMTP-сервер принял письмо. Это не подтверждает доставку во входящие.'


def multipart(fields, file):
    boundary = 'NotificationHub' + uuid.uuid4().hex
    chunks = []
    for key, value in fields.items():
        chunks.extend([f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n'.encode(),
                       str(value).encode('utf-8'), b'\r\n'])
    name = safe_filename(file.name)
    mime = mimetypes.guess_type(name)[0] or 'application/octet-stream'
    chunks.extend([f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{name}"\r\nContent-Type: {mime}\r\n\r\n'.encode('utf-8'),
                   file.read(), f'\r\n--{boundary}--\r\n'.encode()])
    return b''.join(chunks), f'multipart/form-data; boundary={boundary}'


def send_telegram(data, telegram, timeout):
    file = data.get('attachment')
    if file:
        method = 'sendDocument'
        payload, content_type = multipart({'chat_id': data['recipient'], 'caption': data['body']}, file)
    else:
        method = 'sendMessage'
        payload = parse.urlencode({'chat_id': data['recipient'], 'text': data['body']}).encode()
        content_type = 'application/x-www-form-urlencoded'
    url = f'https://api.telegram.org/bot{telegram["bot_token"]}/{method}'
    req = request.Request(url, data=payload, headers={'Content-Type': content_type}, method='POST')
    try:
        with request.urlopen(req, timeout=timeout) as response:
            result = json.loads(response.read(1024 * 1024))
    except error.HTTPError as exc:
        descriptions = {
            400: 'Telegram отклонил запрос. Проверьте chat_id, начало диалога с ботом и размер файла.',
            401: 'Telegram отклонил токен бота.',
            403: 'Бот заблокирован получателем или не имеет права отправлять сообщения в этот чат.',
            404: 'Проверьте токен Telegram-бота.',
            429: 'Слишком частые запросы. Подождите перед повторной отправкой.',
        }
        raise SendError(descriptions.get(exc.code, 'Telegram вернул ошибку сервиса. Проверьте чат перед повтором.'),
                        uncertain=exc.code >= 500) from None
    except (OSError, error.URLError, ValueError):
        raise SendError('Ответ Telegram не получен или повреждён. Перед повтором проверьте чат: сообщение могло уйти.', uncertain=True) from None
    if not isinstance(result, dict) or result.get('ok') is not True:
        raise SendError('Telegram не подтвердил отправку сообщения.')
    if not isinstance(result.get('result'), dict) or not result['result'].get('message_id'):
        raise SendError('Ответ Telegram не содержит подтверждения сообщения. Проверьте чат.', uncertain=True)
    return 'Telegram подтвердил создание сообщения в чате.'


def send_notification(data):
    config = load_config()
    section = channel_config(data['channel'], config)
    timeout = config.get('timeout_seconds', 20)
    if data['channel'] == 'email':
        return send_email(data, section, timeout)
    return send_telegram(data, section, timeout)
