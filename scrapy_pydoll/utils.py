import asyncio
import logging
from typing import Any, Awaitable, Optional, TypeVar

from scrapy.http.headers import Headers


logger = logging.getLogger("scrapy-pydoll")


T = TypeVar("T")


async def _maybe_await(obj: Any) -> Any:
    """Await the object if it's awaitable, otherwise return it."""
    if asyncio.iscoroutine(obj) or asyncio.isfuture(obj):
        return await obj
    return obj


def _encode_body(headers: Headers, text: str) -> tuple[bytes, str]:
    """Encode the body according to the Content-Type header."""
    encoding = "utf-8"
    for name, value in headers.items():
        if name.lower() == b"content-type":
            value_str = value.decode("utf-8") if isinstance(value, bytes) else value
            if "charset=" in value_str:
                encoding = value_str.split("charset=")[-1].split(";")[0].strip()
                break
    
    try:
        body = text.encode(encoding)
    except (UnicodeEncodeError, LookupError):
        logger.warning(f"Failed to encode body with {encoding}, falling back to utf-8")
        body = text.encode("utf-8")
        encoding = "utf-8"
    
    return body, encoding


async def _get_page_content(
    tab: Any,
    spider: Any,
    context_name: Optional[str],
    scrapy_request_url: str,
    scrapy_request_method: str,
) -> str:
    """Get the page content from a Pydoll tab."""
    try:
        return await tab.tab.page_source
    except Exception as ex:
        logger.warning(
            "Failed to get page content for %s: %s",
            scrapy_request_url,
            str(ex),
            extra={
                "spider": spider,
                "context_name": context_name,
                "scrapy_request_url": scrapy_request_url,
                "scrapy_request_method": scrapy_request_method,
                "exception": ex,
            },
            exc_info=True,
        )
        return ""


def _get_float_setting(settings: Any, name: str) -> Optional[float]:
    """Get a float setting, handling None and conversion."""
    value = settings.get(name)
    if value is None:
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        logger.warning(f"Invalid float value for setting {name}: {value}")
        return None
