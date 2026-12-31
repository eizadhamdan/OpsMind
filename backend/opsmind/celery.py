import os

from celery import Celery
from celery.schedules import crontab
from core.config import DATA_DIR

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "opsmind.settings")

app = Celery("opsmind")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
DATA_DIR.mkdir(parents=True, exist_ok=True)
app.conf.beat_schedule_filename = str(DATA_DIR / "celerybeat-schedule")

app.conf.beat_schedule = {
    "memory-expire": {"task": "modules.memory.tasks.expire_memories", "schedule": crontab(minute=0)},
    "memory-consolidate": {"task": "modules.memory.tasks.consolidate_memories", "schedule": crontab(minute=30, hour="*/6")},
    "resume-stuck-runs": {"task": "modules.agents.tasks.resume_stuck_runs", "schedule": crontab(minute="*/5")},
}
