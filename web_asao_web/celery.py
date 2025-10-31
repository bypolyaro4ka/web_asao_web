import os

from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'web_asao_web.settings')

app = Celery('web_asao_web')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()


@app.task(bind=True)
def debug_task(self):  # pragma: no cover - служебная задача
    print(f'Request: {self.request!r}')
