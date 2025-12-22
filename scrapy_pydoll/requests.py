from typing import Any, Iterable, List, Optional

import scrapy
from pydoll.protocol.fetch.types import HeaderEntry
from pydoll.protocol.network.types import CookieParam

from scrapy_pydoll.page_load import PageLoadConfig


class PydollRequest(scrapy.Request):
    """
    A Scrapy Request subclass that enables Pydoll browser rendering.

    This is a convenience class that follows the scrapy-playwright pattern.
    It sets the appropriate meta keys to enable Pydoll processing.

    Args:
        url: The URL to request
        page_methods: List of PageMethod objects to execute on the page
        context: Browser context name (default: "default")
        include_page: If True, keep the page open and include in response.meta
        keep_page: If True, keep the page open for reuse
        download_timeout: Navigation timeout in seconds
        page_load_config: Configuration for page load strategy
        **kwargs: Additional arguments passed to scrapy.Request

    Example:
        from scrapy_pydoll.page_load import SleepConfig, NetworkIdleConfig, WaitForSelectorConfig

        # Using sleep strategy
        yield PydollRequest(
            "https://example.com",
            page_load_config=SleepConfig(duration=3),
            callback=self.parse
        )

        # Using network idle strategy
        yield PydollRequest(
            "https://example.com",
            page_load_config=NetworkIdleConfig(timeout=10, idle_time=1.5),
            callback=self.parse
        )

        # Using wait for selector strategy
        yield PydollRequest(
            "https://example.com",
            page_load_config=WaitForSelectorConfig(selector=".content", timeout=30),
            callback=self.parse
        )
    """

    def __init__(
        self,
        url: str,
        page_methods: Optional[Iterable[Any]] = None,
        context: str = 'default',
        include_page: bool = False,
        download_timeout: Optional[int] = 15,
        keep_page: bool = False,
        page_load_config: Optional[PageLoadConfig] = None,
        headers: Optional[list[HeaderEntry]] = None,
        cookies: Optional[List[CookieParam]] = None,
        **kwargs,
    ):
        if page_methods is None:
            page_methods = []

        meta = kwargs.pop('meta', {})

        # Enable pydoll
        meta['pydoll'] = True
        # Set context
        meta['pydoll_context'] = context
        # Set page methods
        meta['pydoll_page_methods'] = list(page_methods)
        # Keep page open if requested
        meta['pydoll_include_page'] = include_page
        meta['download_timeout'] = download_timeout
        meta['pydoll_keep_page'] = keep_page
        meta['pydoll_headers'] = headers
        meta['pydoll_cookies'] = cookies

        # Set page load config
        if page_load_config:
            meta['pydoll_page_load_config'] = page_load_config

        super().__init__(url, meta=meta, **kwargs)
