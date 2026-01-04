"""
Cookie Jar Example - Scrapy-Pydoll

This example demonstrates how cookie persistence works with Scrapy's CookiesMiddleware.
It shows the complete cookie flow between Scrapy and Pydoll browser automation.

Key Concepts:
1. Initial cookies can be set via the cookies= parameter
2. Browser cookies are automatically extracted and stored in Scrapy's cookiejar
3. Subsequent requests with the same cookiejar automatically include stored cookies
4. No manual cookie management needed - it's all automatic!
"""

import scrapy
from scrapy_pydoll import (
    PydollRequest,
    WaitForSelectorConfig,
    NetworkIdleConfig,
)
from pydoll.protocol.network.types import CookieParam
from pydoll.protocol.fetch.types import HeaderEntry


class CookieJarExampleSpider(scrapy.Spider):
    name = "cookiejar_example"
    
    custom_settings = {
        # Required for Pydoll
        "TWISTED_REACTOR": "twisted.internet.asyncioreactor.AsyncioSelectorReactor",
        "DOWNLOAD_HANDLERS": {
            "http": "scrapy_pydoll.handler.ScrapyPydollDownloadHandler",
            "https": "scrapy_pydoll.handler.ScrapyPydollDownloadHandler",
        },
        
        # Pydoll settings
        "PYDOLL_HEADLESS": False,  # Set to True to run headless
        "PYDOLL_CONCURRENCY": 1,
        "ROBOTSTXT_OBEY": False,
        
        # Cookie settings - IMPORTANT!
        "COOKIES_ENABLED": True,   # Enable CookiesMiddleware (enabled by default)
        "COOKIES_DEBUG": True,     # Enable detailed cookie logging
        
        # Optional: Custom user agent
        "PYDOLL_LAUNCH_OPTIONS": {
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            ]
        },
    }

    def start_requests(self):
        """
        STEP 1: Initial request with cookies
        
        We'll set some initial cookies and use a named cookiejar.
        After this request, any cookies set by the browser will be
        automatically stored by Scrapy's CookiesMiddleware.
        """
        
        # Optional: Define initial cookies to inject
        initial_cookies = [
            CookieParam(
                name="initial_cookie_1",
                value="test_value_1",
                url="https://books.toscrape.com/"
            ),
            CookieParam(
                name="initial_cookie_2", 
                value="test_value_2",
                url="https://books.toscrape.com/"
            ),
        ]
        
        # Optional: Custom headers
        custom_headers = [
            HeaderEntry(
                name="Accept-Language",
                value="en-US,en;q=0.9"
            ),
        ]
        
        self.logger.info("=" * 80)
        self.logger.info("STARTING REQUEST 1: Loading first page with initial cookies")
        self.logger.info(f"Using cookiejar: 'my_session'")
        self.logger.info(f"Initial cookies to set: {len(initial_cookies)}")
        self.logger.info("=" * 80)
        
        yield PydollRequest(
            url="https://books.toscrape.com/",
            callback=self.parse_first_page,
            
            # Set initial cookies (optional)
            cookies=initial_cookies,
            
            # Set custom headers (optional)
            headers=custom_headers,
            
            # Wait for page to load completely
            page_load_config=WaitForSelectorConfig(
                selector=".product_pod",
                timeout=30
            ),
            
            # IMPORTANT: Use a named cookiejar
            # All cookies from this request will be stored under 'my_session'
            meta={'cookiejar': 'my_session'},
        )
        
    def parse_first_page(self, response):
        """
        STEP 2: Process first page and check stored cookies
        
        At this point:
        - The page has loaded in the browser
        - Pydoll extracted all cookies from the browser
        - These cookies were added as Set-Cookie headers
        - CookiesMiddleware saw these headers and stored them in 'my_session' jar
        """
        
        self.logger.info("=" * 80)
        self.logger.info("RESPONSE 1: First page loaded successfully")
        self.logger.info("=" * 80)
        self.logger.info(f"URL: {response.url}")
        self.logger.info(f"Page Title: {response.css('title::text').get()}")
        
        # Check how many Set-Cookie headers were in the response
        # These are the cookies that CookiesMiddleware will store
        set_cookie_headers = response.headers.getlist('Set-Cookie')
        self.logger.info(f"\n📦 Set-Cookie headers in response: {len(set_cookie_headers)}")
        
        if set_cookie_headers:
            self.logger.info("Cookies that will be stored in 'my_session' jar:")
            for i, cookie in enumerate(set_cookie_headers[:5], 1):  # Show first 5
                cookie_str = cookie.decode('utf-8')
                # Extract just the name=value part for cleaner logging
                cookie_name_value = cookie_str.split(';')[0]
                self.logger.info(f"  {i}. {cookie_name_value}")
            if len(set_cookie_headers) > 5:
                self.logger.info(f"  ... and {len(set_cookie_headers) - 5} more")
        
        # Extract some data from the page
        products = response.css('.product_pod')
        self.logger.info(f"\n🔍 Found {len(products)} products on the page")
        
        # STEP 3: Make a second request using the SAME cookiejar
        self.logger.info("\n" + "=" * 80)
        self.logger.info("STARTING REQUEST 2: Loading second page")
        self.logger.info("NOTICE: We're NOT passing cookies= parameter!")
        self.logger.info("CookiesMiddleware will automatically:")
        self.logger.info("  1. Retrieve cookies from 'my_session' jar")
        self.logger.info("  2. Add them as 'Cookie' header to the request")
        self.logger.info("  3. Pydoll will inject them into the browser")
        self.logger.info("=" * 80)
        
        yield PydollRequest(
            url="https://books.toscrape.com/catalogue/category/books/travel_2/index.html",
            callback=self.parse_second_page,
            
            # Wait for network to be idle
            page_load_config=NetworkIdleConfig(
                timeout=10,
                idle_time=1.5
            ),
            
            # SAME cookiejar - cookies will be automatically loaded!
            # No need to pass cookies= parameter
            meta={'cookiejar': 'my_session'},
        )

    def parse_second_page(self, response):
        """
        STEP 4: Verify session continuity
        
        This request automatically received all cookies from the first request!
        The browser session is maintained across requests.
        """
        
        self.logger.info("=" * 80)
        self.logger.info("RESPONSE 2: Second page loaded successfully")
        self.logger.info("=" * 80)
        self.logger.info(f"URL: {response.url}")
        
        # Extract data from the second page
        products = response.css('.product_pod')
        self.logger.info(f"🔍 Found {len(products)} products on second page")
        
        # The session was maintained! Check the logs to see:
        # - "_prepare_cookies" log showing cookies from Scrapy jar
        # - Cookies being set in the browser before navigation
        
        if products:
            self.logger.info("\n📚 First 3 books in Travel category:")
            for i, product in enumerate(products[:3], 1):
                title = product.css('h3 a::attr(title)').get()
                price = product.css('.price_color::text').get()
                self.logger.info(f"  {i}. {title} - {price}")
        
        # Optional: Make a third request to further demonstrate cookie persistence
        self.logger.info("\n" + "=" * 80)
        self.logger.info("STARTING REQUEST 3: Loading third page")
        self.logger.info("Still using the same cookiejar - cookies persist!")
        self.logger.info("=" * 80)
        
        yield PydollRequest(
            url="https://books.toscrape.com/catalogue/category/books/mystery_3/index.html",
            callback=self.parse_third_page,
            page_load_config=WaitForSelectorConfig(
                selector=".product_pod",
                timeout=30
            ),
            meta={'cookiejar': 'my_session'},  # Same session continues!
        )
    
    def parse_third_page(self, response):
        """
        STEP 5: Final verification
        
        Three requests, all using the same cookiejar, all maintaining the session!
        """
        
        self.logger.info("=" * 80)
        self.logger.info("RESPONSE 3: Third page loaded successfully")
        self.logger.info("=" * 80)
        self.logger.info(f"URL: {response.url}")
        
        products = response.css('.product_pod')
        self.logger.info(f"🔍 Found {len(products)} products on third page")
        
        if products:
            self.logger.info("\n📚 First 3 books in Mystery category:")
            for i, product in enumerate(products[:3], 1):
                title = product.css('h3 a::attr(title)').get()
                price = product.css('.price_color::text').get()
                self.logger.info(f"  {i}. {title} - {price}")
        
        self.logger.info("\n" + "=" * 80)
        self.logger.info("✅ COOKIEJAR EXAMPLE COMPLETE!")
        self.logger.info("=" * 80)
        self.logger.info("Summary:")
        self.logger.info("  • 3 requests made using cookiejar 'my_session'")
        self.logger.info("  • Cookies automatically stored after first request")
        self.logger.info("  • Cookies automatically loaded for subsequent requests")
        self.logger.info("  • Session maintained across all requests")
        self.logger.info("  • No manual cookie management needed!")
        self.logger.info("=" * 80)


if __name__ == "__main__":
    # This allows running the spider directly with: python cookiejar_example.py
    from scrapy.crawler import CrawlerProcess
    
    process = CrawlerProcess()
    process.crawl(CookieJarExampleSpider)
    process.start()
