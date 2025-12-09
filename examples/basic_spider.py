"""
Basic example spider using scrapy-pydoll.

This demonstrates the basic usage of the Pydoll download handler.
"""
import scrapy
from scrapy_pydoll import PydollRequest, PageMethod


class BooksSpider(scrapy.Spider):
    name = "books"
    
    custom_settings = {
        # Required: Use asyncio reactor
        "TWISTED_REACTOR": "twisted.internet.asyncioreactor.AsyncioSelectorReactor",
        
        # Required: Set download handlers
        "DOWNLOAD_HANDLERS": {
            "http": "scrapy_pydoll.handler.ScrapyPydollDownloadHandler",
            "https": "scrapy_pydoll.handler.ScrapyPydollDownloadHandler",
        },
        
        # Optional settings
        "PYDOLL_HEADLESS": True,
        "PYDOLL_MAX_PAGES_PER_CONTEXT": 5,
        "CONCURRENT_REQUESTS": 10,
    }

    def start_requests(self):
        # Simple request - just enable pydoll
        yield PydollRequest(
            "https://books.toscrape.com/",
            callback=self.parse
        )

    def parse(self, response):
        # Use standard Scrapy selectors
        for book in response.css('article.product_pod'):
            title = book.css('h3 a::attr(title)').get()
            price = book.css('.price_color::text').get()
            
            yield {
                'title': title,
                'price': price,
            }
        
        # Follow pagination - IMPORTANT: pass pydoll meta!
        next_page = response.css('.next a::attr(href)').get()
        if next_page:
            yield response.follow(
                next_page, 
                callback=self.parse,
                meta={"pydoll": True}  # Required to use Pydoll on next page
            )


class DynamicSpider(scrapy.Spider):
    """Example with page interactions using PageMethod."""
    name = "dynamic"
    
    custom_settings = {
        "TWISTED_REACTOR": "twisted.internet.asyncioreactor.AsyncioSelectorReactor",
        "DOWNLOAD_HANDLERS": {
            "http": "scrapy_pydoll.handler.ScrapyPydollDownloadHandler",
            "https": "scrapy_pydoll.handler.ScrapyPydollDownloadHandler",
        },
        "PYDOLL_HEADLESS": True,
    }

    def start_requests(self):
        # Request with page methods
        yield PydollRequest(
            "https://example.com/dynamic",
            page_methods=[
                PageMethod("wait_for_selector", ".content", timeout=10),
                PageMethod("click", "#load-more"),
                PageMethod("wait_for_load_state", "networkidle"),
            ],
            callback=self.parse
        )

    def parse(self, response):
        # Extract data after page interactions
        items = response.css('.item::text').getall()
        for item in items:
            yield {'item': item}


class AdvancedSpider(scrapy.Spider):
    """Example with page reuse for multiple operations."""
    name = "advanced"
    
    custom_settings = {
        "TWISTED_REACTOR": "twisted.internet.asyncioreactor.AsyncioSelectorReactor",
        "DOWNLOAD_HANDLERS": {
            "http": "scrapy_pydoll.handler.ScrapyPydollDownloadHandler",
            "https": "scrapy_pydoll.handler.ScrapyPydollDownloadHandler",
        },
        "PYDOLL_HEADLESS": True,
    }

    def start_requests(self):
        # Keep page open for custom interactions
        yield PydollRequest(
            "https://example.com/app",
            include_page=True,
            callback=self.interact_with_page
        )

    async def interact_with_page(self, response):
        # Access the page object directly
        page = response.meta["pydoll_page"]
        
        # Perform custom async operations
        await page.click("#tab-1")
        await page.wait_for_selector(".tab-content")
        
        # Get content after first interaction
        html1 = page.content()
        # Process html1...
        
        # Continue with more interactions
        await page.click("#tab-2")
        await page.wait_for_selector(".tab-content")
        
        html2 = page.content()
        # Process html2...
        
        # Don't forget to close the page when done
        await page.tab.stop()
        
        yield {'processed': True}
