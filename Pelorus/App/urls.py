from . import views
from django.urls import path

urlpatterns = [
    path('', views.index, name='home'),
    path('chat/', views.chat, name='chat'),

    #session api
    path("api/sessions/", views.sessions_api, name="sessions_api"),
    path("api/sessions/<uuid:session_id>/", views.session_api, name="session_api"),

    # conversation api
    path("api/sessions/<uuid:session_id>/messages/", views.messages_api, name="messages_api"),
    path("investigations/<uuid:session_id>/delete/", views.del_investigation, name="delete_investigation")
]