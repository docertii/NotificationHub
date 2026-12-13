"""Read recent incoming updates; never print the token or request URL."""
import json
from pathlib import Path
from urllib.request import Request, urlopen


def main():
    try:
        config = json.loads((Path(__file__).resolve().parent / 'config.local.json').read_text(encoding='utf-8-sig'))
        token = config['telegram']['bot_token']
        if not token:
            print('Сначала заполните telegram.bot_token в config.local.json.')
            return 1
        req = Request(f'https://api.telegram.org/bot{token}/getUpdates', data=b'timeout=0', method='POST')
        with urlopen(req, timeout=20) as response:
            data = json.loads(response.read())
        if not data.get('ok'):
            raise ValueError()
        chats = {}
        for update in data.get('result', []):
            message = update.get('message') or update.get('channel_post') or {}
            chat = message.get('chat', {})
            if chat.get('id'):
                chats[chat['id']] = chat.get('title') or chat.get('first_name') or chat.get('type')
        for chat_id, title in chats.items():
            print(f'chat_id: {chat_id} | {title}')
        if not chats:
            print('Новых чатов нет. Отправьте боту /start и повторите.')
        return 0
    except Exception:
        print('Не удалось получить чаты. Проверьте конфигурацию, Интернет и токен. У бота не должен быть настроен webhook; используйте отдельного учебного бота.')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
