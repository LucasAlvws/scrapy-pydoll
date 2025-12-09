"""
Example spider demonstrating different page load strategies.
"""

import scrapy
from scrapy_pydoll import (
    PydollRequest,
    NetworkIdleConfig,
    WaitForSelectorConfig,
    SleepConfig,
    PageLoadStrategy,
)


class PageLoadExampleSpider(scrapy.Spider):
    name = "page_load_example"
    
    def start_requests(self):
        # Example 1: Using Sleep strategy
        # Waits for a fixed duration after page load
        yield PydollRequest(
            "https://books.toscrape.com/",
            keep_page=True,
            callback=self.parse,
            download_timeout=20,
            page_load_config=SleepConfig(duration=3),  # Sleep for 3 seconds
        )
        
        # Example 2: Using Network Idle strategy
        # Waits until network is idle (no pending requests)
        yield PydollRequest(
            "https://books.toscrape.com/catalogue/category/books/travel_2/index.html",
            callback=self.parse,
            page_load_config=NetworkIdleConfig(
                timeout=10,  # Max 10 seconds to wait
                idle_time=1.5  # Network must be idle for 1.5 seconds
            ),
        )
        
        # Example 3: Using Wait For Selector strategy
        # Waits until a specific element appears on the page
        yield PydollRequest(
            "https://books.toscrape.com/",
            callback=self.parse,
            page_load_config=WaitForSelectorConfig(
                selector=".product_pod",  # Wait for product elements
                timeout=30  # Max 30 seconds to wait
            ),
        )
        
        # Example 4: No wait strategy (default)
        # Proceeds immediately after navigation
        yield PydollRequest(
            "https://books.toscrape.com/",
            callback=self.parse,
            # No page_load_config means no wait
        )
        
    def parse(self, response):
        # Extract data from the page
        self.logger.info(f"Loaded page: {response.url}")
        self.logger.info(f"Page title: {response.css('title::text').get()}")
        
        # Count products
        products = response.css('.product_pod')
        self.logger.info(f"Found {len(products)} products")
        
        # Extract some product data
        for product in products[:3]:  # First 3 products
            yield {
                'title': product.css('h3 a::attr(title)').get(),
                'price': product.css('.price_color::text').get(),
                'url': response.urljoin(product.css('h3 a::attr(href)').get()),
            }


# Example of a more complex use case combining strategies
class AdvancedPageLoadSpider(scrapy.Spider):
    name = "advanced_page_load"
    
    def start_requests(self):
        # For initial page load, wait for specific content
        yield PydollRequest(
            "https://books.toscrape.com/",
            callback=self.parse_category_page,
            keep_page=True,  # Keep page open for reuse
            page_load_config=WaitForSelectorConfig(
                selector=".product_pod",
                timeout=30
            ),
        )
    
    def parse_category_page(self, response):
        # Extract categories
        categories = response.css('.side_categories a::attr(href)').getall()
        
        for category_url in categories[:5]:  # First 5 categories
            # For category pages, use network idle to ensure all content loaded
            yield PydollRequest(
                response.urljoin(category_url),
                callback=self.parse_products,
                page_load_config=NetworkIdleConfig(timeout=10, idle_time=1),
            )
    
    def parse_products(self, response):
        # Parse products after ensuring page is fully loaded
        products = response.css('.product_pod')
        
        for product in products:
            yield {
                'category': response.url.split('/')[-2],
                'title': product.css('h3 a::attr(title)').get(),
                'price': product.css('.price_color::text').get(),
            }
