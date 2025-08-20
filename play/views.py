# play/views.py
import secrets, string
from urllib.parse import urlencode
from django.shortcuts import render, redirect

def _code(n=5):
    alphabet = string.ascii_lowercase + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(n))

def home(request):
    return render(request, "play/home.html")

def create_room(request):
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        code = _code()
        # نعرض صفحة فيها الرمز فقط لنسخه
        return render(request, "play/show_code.html", {"code": code, "name": name})
    return redirect("home")

def join_room(request):
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        code = (request.POST.get("code") or "").strip().lower()
        qs = urlencode({"name": name, "role":"player"})
        return redirect(f"/r/{code}/?{qs}")
    return redirect("home")

def spectate_room(request):
    if request.method == "POST":
        name = (request.POST.get("name") or "مشاهد").strip()
        code = (request.POST.get("code") or "").strip().lower()
        qs = urlencode({"name": name, "role":"spectator"})
        return redirect(f"/r/{code}/?{qs}")
    return redirect("home")

def room(request, code):
    return render(request, "play/room.html", {"code": code})
