# Telemetry chart samples

This folder contains standalone JSON chart definitions named by metric and incident key (for example, `error_rate_around_inc-1003.json`). They are retained as reference/sample artifacts and are not loaded by the backend at runtime or by Django's fixture loader.

Keep future chart-definition exports here rather than in the backend source root. Application-owned synthetic data generation lives in `backend/modules/operations/synthetic/`.
