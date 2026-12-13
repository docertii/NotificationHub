import re
from django import forms
from django.conf import settings
from django.core.validators import validate_email


class NotificationForm(forms.Form):
    channel = forms.ChoiceField(label='Канал отправки', choices=[
        ('email', 'Электронная почта'), ('telegram', 'Telegram')])
    recipient = forms.CharField(label='Получатель', max_length=254)
    subject = forms.CharField(label='Тема письма', max_length=200, required=False)
    body = forms.CharField(label='Текст сообщения', max_length=10000,
                           widget=forms.Textarea(attrs={'rows': 7}))
    attachment = forms.FileField(label='Прикрепить файл', required=False)

    def clean(self):
        data = super().clean()
        channel = data.get('channel')
        recipient = data.get('recipient', '')
        subject = data.get('subject', '')
        body = data.get('body', '')
        attachment = data.get('attachment')
        if channel == 'email':
            try:
                validate_email(recipient)
            except forms.ValidationError:
                self.add_error('recipient', 'Введите один корректный адрес электронной почты.')
            if not subject:
                self.add_error('subject', 'Укажите тему письма.')
            if '\r' in subject or '\n' in subject:
                self.add_error('subject', 'Тема должна занимать одну строку.')
        elif channel == 'telegram':
            if not re.fullmatch(r'-?[1-9]\d{0,19}|@[A-Za-z][A-Za-z0-9_]{4,31}', recipient):
                self.add_error('recipient', 'Укажите числовой chat_id или @имя публичного канала. Имя пользователя не подходит.')
            # One Telegram request sends either a text or a document with a caption.
            limit = 1024 if attachment else 4096
            if len(body) > limit:
                self.add_error('body', f'Для Telegram допустимо не более {limit} символов' +
                               (' при наличии файла.' if attachment else '.'))
        if attachment and attachment.size > settings.MAX_ATTACHMENT_BYTES:
            self.add_error('attachment', 'Файл превышает ограничение 10 МБ.')
        return data
