from core.yaml_config import load_yaml


def mcfg() -> dict:
    return load_yaml("memory.yaml")
