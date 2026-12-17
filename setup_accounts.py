"""Local configuration wizard. Does not send credentials or messages."""
import json
import os
from getpass import getpass
from pathlib import Path

root = Path(__file__).resolve().parent
target = root / 'config.local.json'


def main():
    source = target if target.exists() else root / 'config.example.json'
    config = json.loads(source.read_text(encoding='utf-8-sig'))
    print('Настройка NotificationHub. Enter оставляет прежние настройки канала.')
    address = input('Ваша почта для SMTP (или Enter для пропуска): ').strip()
    if address:
        if address.count('@') != 1 or ' ' in address:
            raise ValueError('Проверьте адрес почты.')
        domain = address.split('@')[1].lower()
        defaults = {'gmail.com': 'smtp.gmail.com', 'yandex.ru': 'smtp.yandex.ru',
                    'ya.ru': 'smtp.yandex.ru', 'mail.ru': 'smtp.mail.ru'}
        host = defaults.get(domain) or input('Сервер SMTP вашего провайдера: ').strip()
        port = int(input('Порт SSL 465 или STARTTLS 587 [465]: ') or '465')
        password = getpass('Пароль приложения почты (ввод скрыт): ')
        if not host or port not in (465, 587) or not password:
            raise ValueError('Заполните сервер, порт и пароль приложения.')
        config['smtp'] = dict(host=host, port=port, username=address, from_email=address,
                              security='ssl' if port == 465 else 'starttls', password=password)
    token = getpass('Токен от @BotFather (ввод скрыт, Enter для пропуска): ').strip()
    if token:
        if ':' not in token or not token.split(':')[0].isdigit():
            raise ValueError('Проверьте формат токена Telegram.')
        config['telegram']['bot_token'] = token
    if address or token:
        tmp = root / 'runtime' / 'accounts.tmp'
        tmp.parent.mkdir(exist_ok=True)
        try:
            tmp.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding='utf-8')
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)
        print('Сохранено в config.local.json. Отправка не выполнялась.')
    else:
        print('Настройки не изменены.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyboardInterrupt, EOFError):
        print('Настройка прервана. Проверьте поля и доступ к файлу.')
        raise SystemExit(1)
