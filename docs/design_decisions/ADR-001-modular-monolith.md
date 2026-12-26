# ADR-001: Modular monolith with independent workers
**Status:** accepted. **Context:** six engines, one developer, Windows laptop. **Decision:** one Django project with one app
per engine and a Celery worker process (threads when Celery is off). **Consequences:** simple deployment and transactions;
boundaries enforced by module APIs so services can be extracted later.
