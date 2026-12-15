from copy import deepcopy


def overlay(defaults, overrides):
    """Return an independent configuration with overrides applied."""
    result = deepcopy(defaults)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = overlay(result[key], value)
        elif value:
            result[key] = deepcopy(value)
    return result
