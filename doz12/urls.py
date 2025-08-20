# doz12/urls.py
from django.contrib import admin
from django.urls import path
from play import views as v

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", v.home, name="home"),
    path("create/", v.create_room, name="create_room"),
    path("join/", v.join_room, name="join_room"),
    path("spectate/", v.spectate_room, name="spectate_room"),
    path("r/<slug:code>/", v.room, name="room"),
]
