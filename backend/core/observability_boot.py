_booted = False


def boot_tracing() -> None:
    global _booted
    if _booted:
        return
    _booted = True
    from modules.observability.tracing import init_tracing

    init_tracing()
