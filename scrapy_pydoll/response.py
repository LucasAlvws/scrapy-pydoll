"""
Pydoll-specific Response classes.
"""
from typing import Any, Callable, Optional, Union

from scrapy.http import HtmlResponse, Request


class PydollResponse(HtmlResponse):
    """
    Response subclass that automatically propagates pydoll meta when using follow().
    
    This makes it easier to reuse browser pages across multiple requests without
    manually copying meta keys.
    """
    
    def follow(
        self,
        url: Union[str, Any],
        callback: Optional[Callable] = None,
        method: str = "GET",
        headers: Optional[dict] = None,
        body: Optional[Union[str, bytes]] = None,
        cookies: Optional[dict] = None,
        meta: Optional[dict] = None,
        encoding: Optional[str] = None,
        priority: int = 0,
        dont_filter: bool = False,
        errback: Optional[Callable] = None,
        cb_kwargs: Optional[dict] = None,
        flags: Optional[list] = None,
        download_timeout: Optional[int] = 15000,
    ) -> Request:
        """
        Follow a URL, automatically propagating pydoll meta if keep_page is enabled.
        
        When the response has pydoll_keep_page=True, this method automatically
        includes the necessary meta keys to reuse the same browser tab.
        """
        # Start with provided meta or empty dict
        request_meta = meta.copy() if meta else {}
        request_meta.setdefault("pydoll", True)
        
        # Auto-propagate pydoll meta if keep_page is enabled

        if self.meta.get("pydoll_keep_page"):
            # Propagate pydoll settings
            request_meta.setdefault("pydoll_page", self.meta.get("pydoll_page"))
            request_meta.setdefault("pydoll_keep_page", True)
            request_meta.setdefault("pydoll_context", self.meta.get("pydoll_context"))
        elif self.meta.get("pydoll_include_page"):
            # If include_page was used, propagate that too
            request_meta.setdefault("pydoll_page", self.meta.get("pydoll_page"))
            request_meta.setdefault("pydoll_include_page", True)
        
        if download_timeout:
            request_meta.setdefault("download_timeout", download_timeout)
        
        # Call parent follow with updated meta
        return super().follow(
            url=url,
            callback=callback,
            method=method,
            headers=headers,
            body=body,
            cookies=cookies,
            meta=request_meta,
            encoding=encoding,
            priority=priority,
            dont_filter=dont_filter,
            errback=errback,
            cb_kwargs=cb_kwargs,
            flags=flags,
        )
