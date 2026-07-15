import asyncio
import urllib.parse
import re
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class AmazonScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="Amazon Türkiye",
            base_url="https://www.amazon.com.tr",
        )

    async def search_products(self, query: str) -> List[Product]:
        products = []
        formatted_query = urllib.parse.quote_plus(query.strip())
        search_url = f"{self.base_url}/s?k={formatted_query}"

        print(f"[{self.store_name}] 🛡️ Bot koruması aşılıyor (İnsan Akışı devrede)...")

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True,
                    args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
                )
                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                    viewport={"width": 1440, "height": 900},
                    locale="tr-TR",
                )
                page = await context.new_page()

                await page.add_init_script("""
                    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                """)

                print(f"[{self.store_name}] 🏠 Ana sayfadan oturum çerezi alınıyor...")
                await page.goto(self.base_url, wait_until="domcontentloaded", timeout=15000)
                await page.wait_for_timeout(2000)

                print(f"[{self.store_name}] ⌨️ '{query}' aranıyor...")
                try:
                    search_input = page.locator("input#twotabsearchtextbox, input[name='field-keywords']").first
                    await search_input.fill(query)
                    await page.wait_for_timeout(500)
                    await search_input.press("Enter")
                except Exception:
                    await page.goto(search_url, wait_until="domcontentloaded", timeout=15000)

                await page.wait_for_timeout(4500)

                print(f"[{self.store_name}] 📜 Sayfa aşağı kaydırılıyor (Lazy Load)...")
                for _ in range(5):
                    await page.evaluate("window.scrollBy(0, 800)")
                    await page.wait_for_timeout(700)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")

            all_product_links = soup.select("a[href*='/dp/'], a[href*='/gp/product/']")
            if not all_product_links:
                print(f"[{self.store_name}] ⚠️ '/dp/' içeren link bulunamadı!")
                return products

            print(f"[{self.store_name}] 🔍 Yakalanan potansiyel ürün linki: {len(all_product_links)}")

            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru Devrede!
            query_words = self.normalize_text(query).split()
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "cam", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu"]
            is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

            for idx, link_tag in enumerate(all_product_links[:25]):
                try:
                    raw_url = link_tag["href"]
                    if any(x in raw_url for x in ["/s?", "javascript:", "#customerReviews", "offer-listing"]):
                        continue
                    direct_url = self.clean_url(raw_url)

                    card = (
                        link_tag.find_parent("div", attrs={"data-component-type": "s-search-result"})
                        or link_tag.find_parent("div", class_=re.compile(r".*result.*|.*item.*|.*card.*", re.I))
                        or link_tag.parent
                    )

                    # MUCİZE DÜZELTME 1: STOK DEDEKTÖRÜ
                    card_text = card.get_text(" ", strip=True).lower()
                    if any(x in card_text for x in ["şu anda mevcut değil", "stokta yok", "geçici olarak temin edilemiyor"]):
                        print(f"   [Debug #{idx+1}] ❌ Elendi (Stokta Yok): {direct_url.split('/dp/')[1][:10]}...")
                        continue

                    name_tag = (
                        card.select_one("h2 a span")
                        or card.select_one("h2")
                        or card.select_one(".a-text-normal")
                        or link_tag
                    )
                    product_name = name_tag.text.strip() if name_tag else ""
                    if not product_name or len(product_name) < 5:
                        product_name = link_tag.get("title", "").strip()
                    if not product_name or len(product_name) < 5:
                        img = card.select_one("img[alt]")
                        if img: product_name = img["alt"].strip()

                    if not product_name or len(product_name) < 5:
                        continue

                    # 🔥 YENİ NESİL KESKİN NİŞANCI FİLTRESİ
                    normalized_title = self.normalize_text(product_name)
                    if not all(word in normalized_title for word in query_words):
                        continue

                    # 🔥 AKSESUAR KALKANI
                    product_name_lower = product_name.lower()
                    if not is_accessory_search and any(bad_word in product_name_lower for bad_word in blacklist_accessories):
                        print(f"   [Debug #{idx+1}] ❌ Elendi (Aksesuar Tuzağı): {product_name[:30]}...")
                        continue

                    swatches = card.select("a.s-color-swatch-link, span.s-color-swatch-inner")
                    if len(swatches) > 0:
                        product_name = f"{product_name} (+{len(swatches)} Farklı Renk/Seçenek)"

                    clean_price_val = 0.0
                    
                    # 🔥 KORUNAN AMAZON ÖZEL FİYAT MİMARİSİ (Akıllı avcı kapalı)
                    amazon_price_blocks = card.select("span.a-price")
                    for block in amazon_price_blocks:
                        if "a-text-price" in block.get("class", []):
                            continue # Eski fiyat tuzağını atla
                            
                        offscreen_tag = block.select_one(".a-offscreen")
                        if offscreen_tag:
                            clean_price_val = self.clean_price(offscreen_tag.text)
                            if clean_price_val > 10:
                                break 
                    
                    if clean_price_val < 10:
                        print(f"   [Debug #{idx+1}] ❌ Elendi (Fiyat Bulunamadı veya Satışa Kapalı): {product_name[:30]}...")
                        continue

                    if any(p.direct_url == direct_url for p in products):
                        continue

                    product = Product(
                        product_name=product_name,
                        price=clean_price_val,
                        currency="TRY",
                        store_name=self.store_name,
                        direct_url=direct_url,
                        in_stock=True,
                    )
                    products.append(product)
                    print(f"[{self.store_name}] ✅ EKLENDİ: {product_name[:35]}... | {clean_price_val} TL")
                    
                except Exception as err:
                    continue

        except Exception as e:
            print(f"[{self.store_name}] ❌ Hata: {str(e)}")

        return products


if __name__ == "__main__":
    async def test_run():
        scraper = AmazonScraper()
        results = await scraper.search_products("iPhone 15")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())