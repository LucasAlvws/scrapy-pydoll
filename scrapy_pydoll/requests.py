import scrapy
from typing import Any, Dict, Iterable, Optional


class PydollRequest(scrapy.Request):
    """
    A Scrapy Request subclass that enables Pydoll browser rendering.
    
    This is a convenience class that follows the scrapy-playwright pattern.
    It sets the appropriate meta keys to enable Pydoll processing.
    
    Args:
        url: The URL to request
        page_methods: List of PageMethod objects to execute on the page
        context: Browser context name (default: "default")
        context_kwargs: Kwargs for creating a new context
        include_page: If True, keep the page open and include in response.meta
        **kwargs: Additional arguments passed to scrapy.Request
    
    Example:
        yield PydollRequest(
            "https://example.com",
            page_methods=[
                PageMethod("wait_for_selector", ".content"),
                PageMethod("click", "#button"),
            ],
            callback=self.parse
        )
    """
    
    def __init__(
        self,
        url: str,
        page_methods: Optional[Iterable[Any]] = None,
        context: str = "default",
        context_kwargs: Optional[Dict[str, Any]] = None,
        include_page: bool = False,
        download_timeout: Optional[int] = 15000,
        keep_page: bool = False,
        **kwargs
    ):
        meta = kwargs.pop("meta", {})
        
        # Enable pydoll
        meta["pydoll"] = True
        
        # Set context
        meta["pydoll_context"] = context
        
        # Set context kwargs if provided
        if context_kwargs:
            meta["pydoll_context_kwargs"] = context_kwargs
        
        # Set page methods
        if page_methods:
            meta["pydoll_page_methods"] = list(page_methods)
        
        # Keep page open if requested
        if include_page:
            meta["pydoll_include_page"] = True
        
        if download_timeout:
            meta["download_timeout"] = download_timeout
        
        if keep_page:
            meta["pydoll_keep_page"] = True
        
        super().__init__(url, meta=meta, **kwargs)
