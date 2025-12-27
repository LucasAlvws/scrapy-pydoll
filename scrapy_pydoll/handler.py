import asyncio
import logging
from contextlib import suppress
from dataclasses import dataclass
from functools import partial
from time import time
from typing import Callable, Dict, Optional, Type, TypeVar

from pydoll.browser.chromium import Chrome
from pydoll.browser.options import ChromiumOptions
from pydoll.browser.tab import Tab
from pydoll.protocol.fetch.events import FetchEvent
from pydoll.protocol.network.events import NetworkEvent
from pydoll.protocol.network.types import CookieParam
from scrapy import Spider, signals
from scrapy.core.downloader.handlers.http11 import HTTP11DownloadHandler
from scrapy.crawler import Crawler
from scrapy.http import Request, Response
from scrapy.http.headers import Headers
from scrapy.settings import Settings
from scrapy.utils.defer import deferred_from_coro
from scrapy.utils.reactor import verify_installed_reactor
from twisted.internet.defer import Deferred, inlineCallbacks

from scrapy_pydoll.page import PageMethod
from scrapy_pydoll.page_load import (
    NetworkIdleConfig,
    PageLoadConfig,
    PageLoadStrategy,
    SleepConfig,
    WaitForSelectorConfig,
)
from scrapy_pydoll.response import PydollResponse
from scrapy_pydoll.utils import _encode_body, _get_page_content, _maybe_await

__all__ = ['ScrapyPydollDownloadHandler']


PydollHandler = TypeVar('PydollHandler', bound='ScrapyPydollDownloadHandler')


logger = logging.getLogger('scrapy-pydoll')


DEFAULT_CONTEXT_NAME = 'default'


@dataclass
class PydollTabWrapper:
    """
    Wrapper around pydoll Tab to provide a consistent interface for the BrowserManager.
    Handles async operations and tracks page state.
    """

    tab: Tab  # pydoll Tab
    _cached_url: Optional[str] = None
    _cached_html: Optional[str] = None
    _cached_headers: dict = None
    _cached_status: int = 200

    def __post_init__(self):
        if self._cached_headers is None:
            self._cached_headers = {}

    async def navigate(
        self,
        request: Request,
        timeout: int = 15,
        page_load_config: Optional[PageLoadConfig] = None,
    ):
        """Navigate to URL and cache page state.

        Args:
            url: URL to navigate to
            timeout: Navigation timeout in seconds
            page_load_config: Optional page load strategy configuration
        """
        timeout_seconds = timeout

        logger.info(f'Starting navigation to: {request.url}')
        logger.info(f'Timeout: {timeout}ms ({timeout_seconds}s)')
        if page_load_config:
            logger.info(f'Page load strategy: {page_load_config.strategy.value}')

        try:
            if not self.tab.network_events_enabled:
                await self.tab.enable_network_events()

            async def capture_response(event):
                if event.get('method') == 'Network.responseReceived':
                    response = event.get('params', {}).get('response', {})
                    logger.debug(f'Network response: {response.get("url")}')
                    if response.get('url') == request.url:
                        self._cached_status = response.get('status', 200)
                        self._cached_headers = response.get('headers', {})
                        logger.info(f'Captured status: {self._cached_status}')

            await self.tab.on('Network.responseReceived', capture_response)

            logger.info(f'Calling tab.go_to({request.url})')
            cookies_to_set = request.meta.get('pydoll_cookies') or []
            if cookies_to_set:
                logger.info(f'Setting {len(cookies_to_set)} cookies before navigation')
                for cookie in cookies_to_set:
                    logger.debug(f'Setting cookie: {cookie["name"]}={cookie["value"][:20]}...')
            await self.tab.set_cookies(cookies_to_set)
            await self.setup_header_interception(request)
            await self.tab.go_to(request.url, timeout=int(timeout_seconds))
            # Apply page load strategy
            if page_load_config:
                await self._apply_page_load_strategy(page_load_config)

            logger.info('tab.go_to() completed successfully')
            # Update cache
            await self.update_cache()
            logger.info(f'Navigation complete. Final URL: {self._cached_url}')
        except Exception as exc:
            logger.error(
                f'Navigation failed: {type(exc).__name__}: {exc}',
                exc_info=True,
            )
            raise

    async def setup_header_interception(self, request: Request):
        headers = request.meta.get('pydoll_headers')
        await self.tab.enable_fetch_events()

        async def modify_headers(event):
            request_id = event['params']['requestId']
            await self.tab.continue_request(request_id, headers=headers)

        await self.tab.on(FetchEvent.REQUEST_PAUSED, modify_headers)

    async def click(self, selector: str):
        """Click an element by selector."""
        try:
            element = await self.tab.query(selector, timeout=5, raise_exc=False)
            if element:
                await element.click()
        except Exception:
            pass

    async def wait_for_selector(self, selector: str, timeout: int = 30):
        """Wait for a selector to appear."""
        try:
            element = await self.tab.query(selector, timeout=timeout, raise_exc=True)
            return element is not None
        except Exception:
            return False

    @staticmethod
    async def wait_for_sleep(duration: float):
        """Sleep for a fixed duration.

        Args:
            duration: Time to sleep in seconds
        """
        logger.info(f'Sleeping for {duration} seconds')
        await asyncio.sleep(duration)

    async def wait_for_network_idle(self, timeout=5, idle_time=1):
        """Wait for network to be idle.

        Args:
            timeout: Maximum time to wait in seconds
            idle_time: Time of inactivity to consider network idle in seconds
        """
        logger.info(f'Waiting for network idle (timeout={timeout}s, idle_time={idle_time}s)')
        in_flight = 0
        idle_event = asyncio.Event()
        loop = asyncio.get_event_loop()
        last_activity = loop.time()

        async def on_request(event):
            nonlocal in_flight, last_activity
            in_flight += 1
            last_activity = loop.time()

        async def on_finished(event):
            nonlocal in_flight, last_activity
            in_flight = max(0, in_flight - 1)
            last_activity = loop.time()

        async def idle_watcher():
            while not idle_event.is_set():
                if in_flight == 0:
                    if loop.time() - last_activity >= idle_time:
                        idle_event.set()
                        return
                await asyncio.sleep(0.05)

        await self.tab.enable_network_events()
        req = await self.tab.on(NetworkEvent.REQUEST_WILL_BE_SENT, on_request)
        fin = await self.tab.on(NetworkEvent.LOADING_FINISHED, on_finished)
        fail = await self.tab.on(NetworkEvent.LOADING_FAILED, on_finished)

        asyncio.create_task(idle_watcher())

        try:
            await asyncio.wait_for(idle_event.wait(), timeout=timeout)
        finally:
            await self.tab.remove_callback(req)
            await self.tab.remove_callback(fin)
            await self.tab.remove_callback(fail)

    async def _apply_page_load_strategy(self, config: PageLoadConfig):
        """Apply page load strategy after navigation.

        Args:
            config: Page load configuration
        """
        if config.strategy == PageLoadStrategy.NETWORK_IDLE:
            if isinstance(config, NetworkIdleConfig):
                await self.wait_for_network_idle(timeout=config.timeout, idle_time=config.idle_time)
        elif config.strategy == PageLoadStrategy.WAIT_FOR_SELECTOR:
            if isinstance(config, WaitForSelectorConfig):
                if not config.selector:
                    logger.warning('No selector provided for WAIT_FOR_SELECTOR strategy')
                    return
                logger.info(f'Waiting for selector: {config.selector}')
                await self.wait_for_selector(selector=config.selector, timeout=config.timeout)
        elif config.strategy == PageLoadStrategy.SLEEP:
            if isinstance(config, SleepConfig):
                await self.wait_for_sleep(duration=config.duration)
        elif config.strategy == PageLoadStrategy.NONE:
            logger.info('No page load strategy applied')
        else:
            logger.warning(f'Unknown page load strategy: {config.strategy}')

    async def evaluate(self, script: str):
        """Evaluate JavaScript on the page."""
        return await self.tab.execute_script(script)

    async def type_text(self, selector: str, text: str):
        """Type text into an element."""
        try:
            element = await self.tab.query(selector, timeout=5, raise_exc=False)
            if element:
                await element.type_text(text)
        except Exception:
            pass

    async def scroll_into_view(self, selector: str):
        """Scroll element into view."""
        try:
            element = await self.tab.query(selector, timeout=5, raise_exc=False)
            if element:
                await element.scroll_into_view()
        except Exception:
            pass

    async def update_cache(self):
        """Update cached page state."""
        try:
            self._cached_url = await self.tab.current_url
            self._cached_html = await self.tab.page_source
        except Exception as exc:
            logger.warning(f'Failed to update cache: {exc}')

    def content(self) -> str:
        """Return cached HTML content."""
        return self._cached_html or ''

    def url(self) -> str:
        """Return cached URL."""
        return self._cached_url or ''

    def headers(self) -> dict:
        """Return cached response headers."""
        return self._cached_headers

    def status_code(self) -> int:
        """Return cached HTTP status code."""
        return self._cached_status


@dataclass
class BrowserContextWrapper:
    """Wrapper for browser instance with concurrency control."""

    browser: Chrome
    semaphore: asyncio.Semaphore
    tabs: Dict[str, PydollTabWrapper]  # tab pool


@dataclass
class Config:
    """Configuration for Pydoll download handler."""

    launch_options: dict
    startup_context_kwargs: dict
    headless: bool

    @classmethod
    def from_settings(cls, settings: Settings) -> 'Config':
        return cls(
            launch_options=settings.getdict('PYDOLL_LAUNCH_OPTIONS') or {},
            startup_context_kwargs=settings.getdict('PYDOLL_CONTEXTS') or {},
            headless=settings.getbool('PYDOLL_HEADLESS', True),
        )


class ScrapyPydollDownloadHandler(HTTP11DownloadHandler):
    """Download handler for Scrapy that uses Pydoll for browser automation."""

    def __init__(self, crawler: Crawler) -> None:
        super().__init__(settings=crawler.settings, crawler=crawler)
        verify_installed_reactor('twisted.internet.asyncioreactor.AsyncioSelectorReactor')
        crawler.signals.connect(self._engine_started, signals.engine_started)
        crawler.signals.connect(self._spider_closed, signals.spider_closed)
        self.stats = crawler.stats
        self.config = Config.from_settings(crawler.settings)

        self.browser_launch_lock = asyncio.Lock()
        self.context_launch_lock = asyncio.Lock()
        self.context_wrappers: Dict[str, BrowserContextWrapper] = {}
        self.semaphore = asyncio.Semaphore(value=1)

    @classmethod
    def from_crawler(cls: Type[PydollHandler], crawler: Crawler) -> PydollHandler:
        return cls(crawler)

    def _engine_started(self) -> Deferred:
        """Launch the browser. Use the engine_started signal as it supports returning deferreds."""
        return deferred_from_coro(self._launch())

    async def _spider_closed(self, spider: Spider) -> None:
        """Close the browser when the spider closes."""
        await self._close()

    async def _launch(self) -> None:
        """Launch Pydoll manager and configured startup context(s)."""
        logger.info('Starting Pydoll download handler')

        if self.config.startup_context_kwargs:
            logger.info(
                'Launching %i startup context(s)',
                len(self.config.startup_context_kwargs),
            )
            await asyncio.gather(*[
                self._create_browser_context(name=name, context_kwargs=kwargs)
                for name, kwargs in self.config.startup_context_kwargs.items()
            ])
            logger.info('Startup context(s) launched')
            self.stats.set_value('pydoll/page_count', self._get_total_page_count())

    async def _launch_browser(self, context_name: str) -> Chrome:
        """Launch a browser instance."""
        async with self.browser_launch_lock:
            logger.info("Launching browser for context '%s'", context_name)

            options = ChromiumOptions()

            options.headless = self.config.headless
            # Apply custom launch options
            for arg in self.config.launch_options.get('args', []):
                options.add_argument(arg)

            browser = Chrome(options=options)
            self.stats.inc_value('pydoll/browser_count')
            logger.info("Browser launched for context '%s'", context_name)

            return browser

    async def _create_browser_context(
        self,
        name: str,
        spider: Optional[Spider] = None,
    ) -> BrowserContextWrapper:
        """Create a new browser context."""

        async def _create():
            browser = await self._launch_browser(name)

            self.stats.inc_value('pydoll/context_count')
            logger.debug(
                "Browser context started: '%s'",
                name,
                extra={
                    'spider': spider,
                    'context_name': name,
                },
            )

            self.context_wrappers[name] = BrowserContextWrapper(
                browser=browser,
                semaphore=asyncio.Semaphore(value=1),
                tabs={},
            )
            self._set_max_concurrent_context_count()
            return self.context_wrappers[name]

        # Use context manager se semáforo existir
        async with self.semaphore:
            return await _create()

    async def _create_page(self, request: Request, spider: Spider) -> PydollTabWrapper:
        """Create a new page in a context."""
        context_name = request.meta.setdefault('pydoll_context', DEFAULT_CONTEXT_NAME)

        async with self.context_launch_lock:
            ctx_wrapper = self.context_wrappers.get(context_name)
            if ctx_wrapper is None:
                ctx_wrapper = await self._create_browser_context(
                    name=context_name,
                    spider=spider,
                )

        await ctx_wrapper.semaphore.acquire()

        # Start browser and get tab
        logger.info(f'[Context={context_name}] Starting browser/tab for request: {request.url}')
        pydoll_tab = await ctx_wrapper.browser.start()
        logger.info(f'[Context={context_name}] Browser started, got tab: {pydoll_tab}')
        tab_wrapper = PydollTabWrapper(tab=pydoll_tab)

        self.stats.inc_value('pydoll/page_count')
        total_page_count = self._get_total_page_count()

        logger.info(
            '[Context=%s] New page created, total page count is %i',
            context_name,
            total_page_count,
            extra={
                'spider': spider,
                'context_name': context_name,
                'total_page_count': total_page_count,
                'scrapy_request_url': request.url,
                'scrapy_request_method': request.method,
            },
        )
        self._set_max_concurrent_page_count()

        return tab_wrapper

    def _get_total_page_count(self) -> int:
        """Get total number of pages across all contexts."""
        return sum(len(ctx.tabs) for ctx in self.context_wrappers.values())

    def _set_max_concurrent_page_count(self):
        """Track maximum concurrent page count."""
        count = self._get_total_page_count()
        current_max_count = self.stats.get_value('pydoll/page_count/max_concurrent')
        if current_max_count is None or count > current_max_count:
            self.stats.set_value('pydoll/page_count/max_concurrent', count)

    def _set_max_concurrent_context_count(self):
        """Track maximum concurrent context count."""
        current_max_count = self.stats.get_value('pydoll/context_count/max_concurrent')
        if current_max_count is None or len(self.context_wrappers) > current_max_count:
            self.stats.set_value('pydoll/context_count/max_concurrent', len(self.context_wrappers))

    @inlineCallbacks
    def close(self) -> Deferred:
        """Close the download handler."""
        logger.info('Closing Pydoll download handler')
        yield super().close()
        yield deferred_from_coro(self._close())

    async def _close(self) -> None:
        """Close all browser instances."""
        for ctx in self.context_wrappers.values():
            with suppress(Exception):
                await ctx.browser.stop()
        self.context_wrappers.clear()
        logger.info('All browsers closed')

    def download_request(self, request: Request, spider: Spider) -> Deferred:
        """Download a request using Pydoll if enabled."""
        if request.meta.get('pydoll'):
            return deferred_from_coro(self._download_request(request, spider))
        return super().download_request(request, spider)

    async def _download_request(self, request: Request, spider: Spider) -> Response:
        """Download a request using Pydoll."""
        page = request.meta.get('pydoll_page')
        if not isinstance(page, PydollTabWrapper):
            page = await self._create_page(request=request, spider=spider)

        context_name = request.meta.setdefault('pydoll_context', DEFAULT_CONTEXT_NAME)

        try:
            return await self._download_request_with_page(request, page, spider)
        except Exception as exc:
            if not request.meta.get('pydoll_include_page'):
                logger.warning(
                    'Error during request: %s exc_type=%s exc_msg=%s',
                    request,
                    type(exc),
                    str(exc),
                    extra={
                        'spider': spider,
                        'context_name': context_name,
                        'scrapy_request_url': request.url,
                        'scrapy_request_method': request.method,
                        'exception': exc,
                    },
                    exc_info=True,
                )
                # Close tab
                await page.tab.close()
                self.stats.inc_value('pydoll/page_count/closed')
            raise

    async def _download_request_with_page(self, request: Request, page: PydollTabWrapper, spider: Spider) -> Response:
        """Download a request with a given page."""
        keep_page = request.meta.get('pydoll_keep_page', False)
        include_page = request.meta.get('pydoll_include_page', False)

        # Always store page in meta for access during processing
        request.meta['pydoll_page'] = page

        start_time = time()

        # Get pydoll meta
        pydoll_meta = request.meta
        timeout = pydoll_meta.get('download_timeout', 15)

        # Get page load config
        page_load_config = request.meta.get('pydoll_page_load_config')

        # Prepare cookies from Scrapy request
        self._prepare_cookies(request)

        # Navigate to URL
        logger.debug(f'Navigating to {request.url}. timeout={timeout}')
        await page.navigate(
            request,
            timeout=timeout,
            page_load_config=page_load_config,
        )
        logger.debug(f'Navigation complete, URL: {page.url()}')

        # Apply page methods (actions)
        await self._apply_page_methods(page, request, spider)

        # Update cache after page methods
        await page.update_cache()

        # Get page content from cache
        body_str = page.content()
        logger.debug(f'Got page content, length: {len(body_str)}')
        if not body_str:
            # Fallback: try to get directly from tab
            body_str = await _get_page_content(
                tab=page,
                spider=spider,
                context_name=request.meta.get('pydoll_context'),
                scrapy_request_url=request.url,
                scrapy_request_method=request.method,
            )

        request.meta['download_latency'] = time() - start_time

        # Get response details
        status = page.status_code()
        headers = Headers(page.headers())
        headers.pop('Content-Encoding', None)

        # Extract cookies from browser and add to response headers
        await self._extract_cookies(page, headers)

        final_url = page.url()
        # Decide whether to close the page
        should_close = not (keep_page or include_page)
        if should_close:
            logger.debug(f'Closing page for {request.url} (keep_page={keep_page}, include_page={include_page})')
            await page.tab.close()
            self.stats.inc_value('pydoll/page_count/closed')

            # Release semaphore
            context_name = request.meta.get('pydoll_context', DEFAULT_CONTEXT_NAME)
            if context_name in self.context_wrappers:
                self.context_wrappers[context_name].semaphore.release()
        else:
            logger.debug(
                f'Keeping page open for {request.url} (keep_page={keep_page}, include_page={include_page})'  # noqa: E501
            )

        # Encode body
        body, encoding = _encode_body(headers=headers, text=body_str)

        # Build response meta
        response_meta = {}

        # Propagate page to response meta if keeping it for reuse
        if keep_page:
            response_meta['pydoll_page'] = page
            response_meta['pydoll_keep_page'] = True
            response_meta['pydoll_context'] = request.meta.get('pydoll_context')

        if include_page:
            response_meta['pydoll_page'] = page
            response_meta['pydoll_include_page'] = True

        # Return PydollResponse (auto-propagates meta in follow())
        return PydollResponse(
            url=final_url,
            status=status,
            headers=headers,
            body=body,
            request=request,
            flags=['pydoll'],
            encoding=encoding,
        )

    async def _apply_page_methods(self, page: PydollTabWrapper, request: Request, spider: Spider) -> None:
        """Apply page methods (actions) to the page."""
        page_methods = request.meta.get('pydoll_page_methods') or ()

        # Convert dict to list if needed
        if isinstance(page_methods, dict):
            page_methods = page_methods.values()

        for page_method in page_methods:
            await self._execute_page_method(page_method, page, request, spider)

    async def _execute_page_method(
        self,
        page_method: PageMethod,
        page: PydollTabWrapper,
        request: Request,
        spider: Spider,
    ) -> None:
        """Execute a single page method."""
        context_name = request.meta.get('pydoll_context')

        # Obter o método
        method = self._get_page_method(page_method, page)
        if method is None:
            return

        # Executar método
        try:
            page_method.result = await _maybe_await(method(*page_method.args, **page_method.kwargs))
            await asyncio.sleep(0.2)  # Pequeno delay após cada ação
        except Exception as exc:
            logger.error(
                'Error executing %r: %s',
                page_method,
                exc,
                extra=self._get_log_context(spider, context_name, request),
                exc_info=True,
            )
        return {
            'spider': spider,
            'context_name': context_name,
            'scrapy_request_url': request.url,
            'scrapy_request_method': request.method,
        }

    @staticmethod
    def _get_page_method(page_method: PageMethod, page: PydollTabWrapper) -> Optional[Callable]:
        """Get the method from PageMethod, handling both callable and string methods."""
        try:
            if callable(page_method.method):
                return partial(page_method.method, page)
            return getattr(page, page_method.method)
        except AttributeError as exc:
            logger.warning(
                "Ignoring %r: could not find method '%s'",
                page_method,
                page_method.method,
                extra={'exception': exc},
                exc_info=True,
            )
            return None

    @staticmethod
    def _prepare_cookies(request: Request) -> None:
        """Prepare cookies from Scrapy request headers to Pydoll."""
        cookies = request.meta.get('pydoll_cookies', [])
        initial_cookie_count = len(cookies)

        # Parse Cookie header from Scrapy's cookiejar
        cookie_header = request.headers.get('Cookie')
        if cookie_header:
            try:
                cookie_str = cookie_header.decode('utf-8')
                logger.info(f'Found Cookie header from Scrapy: {cookie_str[:100]}...')
                for cookie in cookie_str.split(';'):
                    if '=' in cookie:
                        name, value = cookie.strip().split('=', 1)
                        cookies.append(
                            CookieParam(
                                name=name,
                                value=value,
                                url=request.url,
                            )
                        )
                        logger.debug(f'Added cookie from Scrapy jar: {name}={value[:20]}...')
            except Exception as exc:
                logger.warning(
                    'Failed to parse Cookie header: %s',
                    exc,
                    exc_info=True,
                )
        else:
            logger.info('No Cookie header from Scrapy cookiejar')

        if cookies:
            logger.info(
                f'Initial cookies: {initial_cookie_count}, cookies from jar: {len(cookies) - initial_cookie_count}'
            )
            request.meta['pydoll_cookies'] = cookies
        else:
            logger.info('No cookies to set')

    @staticmethod
    async def _extract_cookies(page: PydollTabWrapper, headers: Headers) -> None:
        """Extract cookies from Pydoll page and add to response headers."""
        try:
            cookies = await page.tab.get_cookies()
            logger.info(f'Extracted {len(cookies)} cookies from browser')
            set_cookie_list = []

            for cookie in cookies:
                # Format as Set-Cookie header value
                # Basic format: key=value
                cookie_str = f'{cookie["name"]}={cookie["value"]}'

                # Append attributes
                if 'domain' in cookie:
                    cookie_str += f'; Domain={cookie["domain"]}'
                if 'path' in cookie:
                    cookie_str += f'; Path={cookie["path"]}'
                if 'expires' in cookie:
                    pass
                if cookie.get('secure'):
                    cookie_str += '; Secure'
                if cookie.get('httpOnly'):
                    cookie_str += '; HttpOnly'
                if cookie.get('sameSite'):
                    # CDP uses CamelCase (Strict), Set-Cookie uses Strict/Lax/None
                    cookie_str += f'; SameSite={cookie["sameSite"]}'

                logger.debug(f'Cookie: {cookie["name"]}={cookie["value"][:20]}')
                set_cookie_list.append(cookie_str.encode('utf-8'))

            if set_cookie_list:
                logger.info(f'Adding {len(set_cookie_list)} Set-Cookie headers to response')
                headers[b'Set-Cookie'] = set_cookie_list
            else:
                logger.info('No cookies to add to response headers')

        except Exception as exc:
            logger.warning(
                'Failed to extract cookies: %s',
                exc,
                exc_info=True,
            )
