from django.http import HttpResponse

def compose(request):
    return HttpResponse('NotificationHub: подготовка приложения уведомлений.')
