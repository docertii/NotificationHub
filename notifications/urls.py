from django.urls import path
from . import views

urlpatterns = [
    path('', views.compose, name='compose'),
    path('history/', views.history, name='history'),
    path('setup/', views.setup, name='setup'),
]
