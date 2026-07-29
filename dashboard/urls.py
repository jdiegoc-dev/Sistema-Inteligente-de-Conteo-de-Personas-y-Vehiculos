from django.urls import path
from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('video_feed/', views.video_feed, name='video_feed'),
    path('estadisticas_json/', views.estadisticas_json, name='estadisticas_json'),
    path('descargar_csv/', views.descargar_csv, name='descargar_csv'),
]
