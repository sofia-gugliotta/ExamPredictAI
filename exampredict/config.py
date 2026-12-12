"""Active model default, verified against official docs on 2026-11-06."""
DEFAULT_MODEL = 'gpt-5.4-mini'
RETIRED_DEFAULTS = {'gpt-4.1-mini','gpt-4.1-mini-2025-04-14','gpt-5-mini','gpt-5-mini-2025-08-07'}

def configured_model(value=None):
    value=(value or '').strip()
    return DEFAULT_MODEL if not value or value in RETIRED_DEFAULTS else value

def request_options(model):
    # Only apply capabilities verified for this model; custom models retain their own defaults.
    if model in {DEFAULT_MODEL,'gpt-5.4-mini-2026-03-17'}:
        return {'reasoning':{'effort':'none'}}
    return {}
