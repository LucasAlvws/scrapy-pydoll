"""Page load strategy configuration for Pydoll requests."""

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class PageLoadStrategy(str, Enum):
    """Available page load strategies."""
    
    NONE = "none"  # No wait after navigation
    NETWORK_IDLE = "network_idle"  # Wait for network to be idle
    WAIT_FOR_SELECTOR = "wait_for_selector"  # Wait for a specific selector
    SLEEP = "sleep"  # Sleep for a fixed duration


@dataclass
class PageLoadConfig:
    """Base configuration for page load strategies."""
    
    strategy: PageLoadStrategy = PageLoadStrategy.NONE
    
    def __post_init__(self):
        """Validate configuration."""
        if isinstance(self.strategy, str):
            self.strategy = PageLoadStrategy(self.strategy)


@dataclass
class NetworkIdleConfig(PageLoadConfig):
    """Configuration for network idle strategy.
    
    Args:
        timeout: Maximum time to wait for network idle (seconds)
        idle_time: Time of inactivity to consider network idle (seconds)
    """
    
    strategy: PageLoadStrategy = PageLoadStrategy.NETWORK_IDLE
    timeout: int = 5
    idle_time: float = 1.0


@dataclass
class WaitForSelectorConfig(PageLoadConfig):
    """Configuration for wait for selector strategy.
    
    Args:
        selector: CSS selector to wait for
        timeout: Maximum time to wait for selector (seconds)
    """
    
    strategy: PageLoadStrategy = PageLoadStrategy.WAIT_FOR_SELECTOR
    selector: str = ""
    timeout: int = 30


@dataclass
class SleepConfig(PageLoadConfig):
    """Configuration for sleep strategy.
    
    Args:
        duration: Time to sleep after navigation (seconds)
    """
    
    strategy: PageLoadStrategy = PageLoadStrategy.SLEEP
    duration: float = 2.0
