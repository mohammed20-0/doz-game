# Doz 12 – V3
- دخول/إنشاء/مشاهدة من صفحة واحدة.
- انتظار حتى ينضم اللاعب الثاني.
- إزالة تلقائية لقطعة أو قطعتين عند تكوين 1 أو 2 ثلاثيات في نقلة واحدة.
- مؤقت 45 ثانية مع تحذير "راح تنلاص حجي!!" وتمرير الدور عند الانتهاء.
- شاشة فوز/خسارة + تسجيل نتائج في SQLite.
## تشغيل
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
daphne -b 0.0.0.0 -p 8000 doz12.asgi:application
