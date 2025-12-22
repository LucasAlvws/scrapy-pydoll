# scrapy-pydoll
A scrapy plugin that uses pydoll for browser automation in Scrapy spiders.

## Features
- 🚀 Seamless integration with Scrapy
- 🎯 Multiple page load strategies (NetworkIdle, WaitForSelector, Sleep)
- 🔄 Page reuse for efficient scraping
- 🎬 PageMethod support for browser actions

# Issue description: [Issue Pydoll](https://github.com/autoscrape-labs/pydoll/issues/248)

Make it trivial to use Pydoll inside Scrapy without custom glue code. The plugin should let a spider opt-in per request to drive a headless tab, run small actions (clicks, waits), and return a rendered `HtmlResponse` that plays nicely with Scrapy selectors. It should feel like standard Scrapy, just powered by Pydoll when needed.

**Proposed API**  
- Installable optional plugin: `pip install scrapy-pydoll`  
- Enable via settings:
```python
PYDOLL_ENABLED = True
PYDOLL_CONCURRENCY = 2
PYDOLL_BROWSER_OPTIONS = { "geolocation": "GB", "headless": True }
```

- Per-request opt-in (meta) or helper Request:
```python
yield scrapy.Request(
    url,
    meta={
        "pydoll": {
            "actions": [
                {"type": "wait", "for": "networkidle"},
                {"type": "click", "selector": "#show-more"},
            ],
            "timeout": 15000,
        },
        "cookiejar": "sessionA",
    },
    callback=self.parse_page,
)

# or
yield PydollRequest(url, actions=[...], timeout=15000)
```

**Requirements (MVP)**  
- [x] Deterministic rendered `HtmlResponse` compatible with `.css()` / `.xpath()`  
- [x] Wait strategies: `networkidle`, `selector`, `sleep(ms)`  
- [x] Small action set: `click`, `type`, `scroll`  
- [x] Per-request headers/cookies merged with Pydoll context  
- [ ] Session reuse by `cookiejar`; graceful shutdown on `spider_closed`  
- [ ] Timeouts, retries surfaced as `IgnoreRequest` or similar  

**Follow-ups**  
- [ ] Optionally attach Markdown (`return_markdown=True`) once exporter exists  
- [ ] Network record on error (integration with recorder feature)  
- [ ] Page bundle snapshot on exception for offline debugging  
- [ ] WebPoet/Scrapy-Poet provider to inject a `Tab` or rendered HTML  

**Example Spider**  
```python
class ExampleSpider(scrapy.Spider):
    name = "example"

    def start_requests(self):
        yield scrapy.Request(
            "https://example.com/products",
            meta={"pydoll": {
                "actions": [{"type": "wait", "for": "networkidle"}],
                "timeout": 15000
            }},
            callback=self.parse_list
        )

    def parse_list(self, response):
        for href in response.css(".item a::attr(href)").getall():
            yield scrapy.Request(
                response.urljoin(href),
                meta={"pydoll": {"actions": [{"type": "click", "selector": "#accept"}]}},
                callback=self.parse_item
            )

    def parse_item(self, response):
        yield {
            "title": response.css("h1::text").get(),
            "price": response.css(".price::text").get(),
        }
```

## Page Load Strategies

The plugin supports multiple page load strategies to handle different scenarios:

### 1. Sleep Strategy
Waits for a fixed duration after page load:
```python
from scrapy_pydoll import PydollRequest, SleepConfig

yield PydollRequest(
    "https://example.com",
    page_load_config=SleepConfig(duration=3),  # Sleep for 3 seconds
    callback=self.parse,
)
```

### 2. Network Idle Strategy
Waits until network is idle (no pending requests):
```python
from scrapy_pydoll import PydollRequest, NetworkIdleConfig

yield PydollRequest(
    "https://example.com",
    page_load_config=NetworkIdleConfig(
        timeout=10,  # Max 10 seconds to wait
        idle_time=1.5  # Network must be idle for 1.5 seconds
    ),
    callback=self.parse,
)
```

### 3. Wait For Selector Strategy
Waits until a specific element appears on the page:
```python
from scrapy_pydoll import PydollRequest, WaitForSelectorConfig

yield PydollRequest(
    "https://example.com",
    page_load_config=WaitForSelectorConfig(
        selector=".content",  # CSS selector to wait for
        timeout=30  # Max 30 seconds to wait
    ),
    callback=self.parse,
)
```

### 4. No Wait (Default)
Proceeds immediately after navigation:
```python
from scrapy_pydoll import PydollRequest

yield PydollRequest(
    "https://example.com",
    callback=self.parse,
    # No page_load_config = no wait
)
```

## Custom Headers and Cookies

You can pass custom headers and cookies to be used in the Pydoll request. These are merged with the browser context.

```python
from scrapy_pydoll import PydollRequest

cookies = [
    (CookieParam(name="session_id", value="a1b2c3d4e5f6g7h8", url="https://books.toscrape.com/")),
    (CookieParam(name="user_preference", value="dark_mode", url="https://books.toscrape.com/")),
]

headers = [
    HeaderEntry(name="User-Agent", value="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"),
    HeaderEntry(name="Accept-Language", value="en-US,en;q=0.9"),
]

yield PydollRequest(
    "https://example.com/api/data",
    cookies=cookies,
    headers=headers,
    callback=self.parse
)
```

## Complete Example

```python
import scrapy
from scrapy_pydoll import (
    PydollRequest,
    NetworkIdleConfig,
    WaitForSelectorConfig,
    SleepConfig,
)

class MySpider(scrapy.Spider):
    name = "my_spider"
    
    def start_requests(self):
        # For pages with dynamic content
        yield PydollRequest(
            "https://example.com/products",
            keep_page=True,  # Keep page open for reuse
            page_load_config=WaitForSelectorConfig(
                selector=".product_pod",
                timeout=30
            ),
            callback=self.parse,
        )
    
    def parse(self, response):
        # Extract data after page is fully loaded
        for product in response.css('.product_pod'):
            yield {
                'title': product.css('h3 a::attr(title)').get(),
                'price': product.css('.price_color::text').get(),
            }
```

See `examples/page_load_strategies_example.py` for more detailed examples.
