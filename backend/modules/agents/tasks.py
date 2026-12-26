from celery import shared_task


@shared_task(name="modules.agents.tasks.execute_run_task", acks_late=True)
def execute_run_task(run_id: str) -> None:
    from modules.agents.runner import execute_run

    execute_run(run_id)


@shared_task(name="modules.agents.tasks.resume_run_task", acks_late=True)
def resume_run_task(run_id: str) -> None:
    from modules.agents.runner import resume_run_now

    resume_run_now(run_id)


@shared_task(name="modules.agents.tasks.recover_run_task", acks_late=True)
def recover_run_task(run_id: str) -> None:
    from modules.agents.runner import recover_run

    recover_run(run_id)


@shared_task(name="modules.agents.tasks.resume_stuck_runs")
def resume_stuck_runs() -> list[str]:
    from modules.agents.runner import resume_stuck_runs as _r

    return _r()
