import os

os.environ.setdefault("OPSMIND_MOCK_LLM", "true")
os.environ.setdefault("STORAGE_BACKEND", "filesystem")
os.environ.setdefault("NEO4J_ENABLED", "false")
os.environ.setdefault("USE_CELERY", "false")
os.environ.setdefault("PHOENIX_ENABLED", "false")
os.environ.setdefault("REDIS_URL", "")
