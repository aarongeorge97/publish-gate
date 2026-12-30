"""A check to run before a push: private names, secrets, dead local links and commit identity."""
from .gate import check, load_rules

__all__ = ["check", "load_rules"]
__version__ = "0.1.0"
