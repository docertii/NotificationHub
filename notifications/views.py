import uuid
from django.contrib import messages
from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods, require_GET
from .configuration import ConfigurationError, channel_statuses
from .forms import NotificationForm
from .journal import record, recent
from .senders import SendError, send_notification, safe_filename


@require_http_methods(['GET', 'POST'])
def compose(request):
    form = NotificationForm(request.POST or None, request.FILES or None)
    if request.method == 'POST':
        operation_id = uuid.uuid4().hex
        if form.is_valid():
            data = form.cleaned_data
            file = data.get('attachment')
            name = safe_filename(file.name) if file else ''
            try:
                # If logging is unavailable, no external request is made.
                record(operation_id, data['channel'], data['recipient'], 'started', 'Начата попытка отправки.', name)
            except OSError:
                form.add_error(None, 'Журнал недоступен. Отправка не выполнялась. Проверьте папку runtime.')
            else:
                try:
                    detail = send_notification(data)
                    status = 'accepted'
                except ConfigurationError as error:
                    detail, status = str(error), 'failed'
                except SendError as error:
                    detail, status = str(error), 'unknown' if error.uncertain else 'failed'
                except Exception:
                    # Do not expose SMTP credentials or the token embedded in the API URL.
                    detail, status = 'Внутренняя ошибка. Результат не подтверждён; перед повтором проверьте получателя.', 'unknown'
                try:
                    record(operation_id, data['channel'], data['recipient'], status, detail, name)
                except OSError:
                    detail += ' Итог не записан в журнал: проверьте права на папку runtime.'
                if status == 'accepted':
                    messages.success(request, detail)
                    return redirect('compose')
                form.add_error(None, detail)
        else:
            try:
                channel = request.POST.get('channel', '')
                record(operation_id, channel if channel in ('email', 'telegram') else '',
                       request.POST.get('recipient', ''), 'invalid', 'Форма не прошла проверку. Внешний запрос не выполнялся.')
            except OSError:
                form.add_error(None, 'Не удалось записать ошибку заполнения в журнал.')
    return render(request, 'notifications/compose.html', {'form': form, 'statuses': channel_statuses()})


@require_GET
def history(request):
    rows, warning = recent()
    return render(request, 'notifications/history.html', {'rows': rows, 'warning': warning})


@require_GET
def setup(request):
    return render(request, 'notifications/setup.html', {'statuses': channel_statuses()})
