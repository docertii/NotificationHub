"""Append-only JSON Lines journal for a single local application process."""
from collections import deque
from datetime import datetime
import json
import os
import threading
from zoneinfo import ZoneInfo
from django.conf import settings

_lock = threading.Lock()
STATUS_LABELS = {
    'started': 'Нет окончательного результата',
    'accepted': 'Принято сервисом',
    'failed': 'Не отправлено',
    'unknown': 'Результат не подтверждён',
    'invalid': 'Ошибка заполнения',
}


def record(operation_id, channel, recipient, status, detail, attachment=''):
    event = {
        'id': operation_id,
        'timestamp': datetime.now(ZoneInfo(settings.TIME_ZONE)).isoformat(timespec='seconds'),
        'channel': channel, 'recipient': recipient[:254],
        'status': status, 'detail': detail, 'attachment': attachment,
    }
    with _lock:
        settings.LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with settings.LOG_PATH.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + '\n')
            stream.flush()
            os.fsync(stream.fileno())


def recent(limit=100):
    """Display one row per attempt; the underlying file retains both events."""
    try:
        with _lock, settings.LOG_PATH.open(encoding='utf-8') as stream:
            lines = deque(stream, maxlen=limit * 2 + 20)
    except FileNotFoundError:
        return [], ''
    except (OSError, UnicodeError):
        return [], 'Не удалось прочитать журнал. Проверьте доступ к папке runtime.'
    events = {}
    damaged = 0
    for line in lines:
        try:
            event = json.loads(line)
            if not isinstance(event, dict) or not all(k in event for k in ('id', 'timestamp', 'channel', 'recipient', 'status', 'detail')):
                raise ValueError()
            event['label'] = STATUS_LABELS.get(event['status'], 'Неизвестный статус')
            event['channel_label'] = {'email': 'Email', 'telegram': 'Telegram'}.get(event['channel'], 'Не выбран')
            event['display_time'] = datetime.fromisoformat(event['timestamp']).strftime('%d.%m.%Y %H:%M:%S')
            events[event['id']] = event
        except (ValueError, KeyError, TypeError):
            damaged += 1
    rows = sorted(events.values(), key=lambda event: event['timestamp'], reverse=True)[:limit]
    return rows, ('В журнале есть повреждённые записи; они пропущены.' if damaged else '')
