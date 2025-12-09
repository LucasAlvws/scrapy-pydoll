from .requests import PydollRequest
from .page import PageMethod
from .page_load import (
    PageLoadStrategy,
    PageLoadConfig,
    NetworkIdleConfig,
    WaitForSelectorConfig,
    SleepConfig,
)

__version__ = "0.0.1"

__all__ = [
    "PydollRequest",
    "PageMethod",
    "PageLoadStrategy",
    "PageLoadConfig",
    "NetworkIdleConfig",
    "WaitForSelectorConfig",
    "SleepConfig",
]
