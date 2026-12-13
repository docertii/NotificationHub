import json
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email


class ConfigurationError(Exception):
    pass


def load_config():
    """Read local configuration on every request: editing needs no restart."""
    try:
        with settings.CONNECTION_CONFIG.open(encoding='utf-8-sig') as stream:
            result = json.load(stream)
        if not isinstance(result, dict):
            raise ValueError()
        timeout = result.get('timeout_seconds', 20)
        if type(timeout) is not int or not 1 <= timeout <= 60:
            raise ValueError()
        return result
    except FileNotFoundError:
        raise ConfigurationError('Создайте config.local.json по образцу config.example.json.') from None
    except (OSError, ValueError, UnicodeError):
        raise ConfigurationError('Не удалось прочитать конфигурацию. Проверьте JSON и timeout_seconds (1–60).') from None


def channel_config(channel, config):
    key = 'smtp' if channel == 'email' else 'telegram'
    section = config.get(key)
    if not isinstance(section, dict):
        raise ConfigurationError(f'В конфигурации отсутствует раздел {key}.')
    if channel == 'email':
        required = ('host', 'username', 'password', 'from_email')
        if any(not isinstance(section.get(k), str) or not section[k].strip() for k in required):
            raise ConfigurationError('SMTP не настроен: заполните сервер, логин, пароль приложения и адрес отправителя.')
        if type(section.get('port')) is not int or not 1 <= section['port'] <= 65535:
            raise ConfigurationError('Порт SMTP должен быть числом от 1 до 65535.')
        if section.get('security') not in ('ssl', 'starttls'):
            raise ConfigurationError('Для SMTP выберите security: ssl или starttls.')
        try:
            validate_email(section['from_email'])
        except ValidationError:
            raise ConfigurationError('В конфигурации некорректный адрес отправителя.') from None
    elif not isinstance(section.get('bot_token'), str) or not section['bot_token'].strip():
        raise ConfigurationError('Telegram не настроен: укажите bot_token в config.local.json.')
    return section


def channel_statuses():
    result = []
    for channel, title in [('email', 'Электронная почта'), ('telegram', 'Telegram')]:
        try:
            channel_config(channel, load_config())
            result.append({'title': title, 'ready': True, 'detail': 'Настройки заполнены'})
        except ConfigurationError as error:
            result.append({'title': title, 'ready': False, 'detail': str(error)})
    return result
