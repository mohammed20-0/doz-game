# play/routing.py
from django.urls import path
from .consumers import MatchConsumer

websocket_urlpatterns = [
    path("ws/match/<slug:code>/", MatchConsumer.as_asgi()),
]
