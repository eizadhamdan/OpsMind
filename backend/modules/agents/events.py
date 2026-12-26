from modules.agents.models import RunEvent
from modules.observability.recorder import jsonable


def emit(run_id: str, type: str, payload: dict | None = None) -> None:
    RunEvent.objects.create(run_id=run_id, type=type, payload=jsonable(payload or {}, limit=60000))
