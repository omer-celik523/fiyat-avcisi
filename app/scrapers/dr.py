import asyncio
import urllib.parse
import re
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class DrScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="D&R",
            base_url="https://www.dr.com.tr",
        )

    # 🔥 MİMARİ TEMİZLİK: Eski "normalize_turkish" fonksiyonunu sildik, 
    # çünkü artık BaseScraper'dan gelen kusursuz normalize_text var!

    async def search_products(self, query: str) -> List[Product]:
        products = []
        formatted_query = urllib.parse.quote(query.strip())
        search_url = f"{self.base_url}/search?q={formatted_query}"

        print(f"[{self.store_name}] 🚀 Doğrudan arama sonuçlarına ışınlanıyor...")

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

                await page.goto(search_url, wait_until="domcontentloaded", timeout=60000)
                await page.wait_for_timeout(5000)

                try:
                    cookie_btn = page.locator("button:has-text('Kabul Et'), button:has-text('Tümünü Kabul Et'), button:has-text('Anladım'), .cookie-close, #onetrust-accept-btn-handler").first
                    await cookie_btn.click(force=True, timeout=2000)
                except Exception:
                    pass

                print(f"[{self.store_name}] 📜 Gizli ürünler için derin kaydırma yapılıyor...")
                for _ in range(8):
                    await page.evaluate("window.scrollBy(0, 900)")
                    await page.wait_for_timeout(1000)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")

            grid_links = soup.select(".prd-link, .product-img a, div[class*='product'] a, a[class*='product']")
            all_product_links = grid_links if grid_links else soup.find_all("a", href=True)

            print(f"[{self.store_name}] 🔍 İncelenen potansiyel ürün linki: {len(all_product_links)}")
            
            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru Devrede!
            query_words = self.normalize_text(query).split()
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "cam", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu"]
            is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

            for idx, link_tag in enumerate(all_product_links):
                try:
                    raw_url = link_tag.get("href", "")
                    if any(x in raw_url for x in ["/arama", "javascript:", "/sepet", "/giris", "/iletisim", "facebook", "twitter"]):
                        continue
                    direct_url = self.clean_url(raw_url)

                    card = (
                        link_tag.find_parent("div", class_=re.compile(r".*product.*|.*card.*|.*item.*|.*box.*", re.I))
                        or link_tag.parent
                    )

                    name_tag = (
                        card.select_one("h3, h2, h4")
                        or card.select_one(".product-title")
                        or card.select_one(".name, .title, .prd-name")
                        or link_tag
                    )
                    product_name = name_tag.text.strip() if name_tag else ""
                    if len(product_name) < 3:
                        product_name = link_tag.get("title", "").strip()
                    if len(product_name) < 3:
                        img = card.select_one("img[alt]")
                        if img: product_name = img["alt"].strip()

                    if len(product_name) < 3:
                        continue

                    # 🔥 YENİ NESİL KESKİN NİŞANCI FİLTRESİ
                    normalized_title = self.normalize_text(product_name)
                    if not all(word in normalized_title for word in query_words):
                        continue

                    # 🔥 AKSESUAR KALKANI
                    product_name_lower = product_name.lower()
                    if not is_accessory_search and any(bad_word in product_name_lower for bad_word in blacklist_accessories):
                        continue

                    # Zaten çok güçlü olan fiyat ayıklayıcımız devrede
                    clean_price_val = self.extract_smart_price(card)
                    
                    if clean_price_val < 10:
                        continue

                    if any(p.direct_url == direct_url for p in products):
                        continue

                    products.append(Product(
                        product_name=product_name,
                        price=clean_price_val,
                        currency="TRY",
                        store_name=self.store_name,
                        direct_url=direct_url,
                        in_stock=True,
                    ))
                except Exception:
                    continue

        except Exception as e:
            print(f"[{self.store_name}] ❌ Hata: {str(e)}")

        return products

if __name__ == "__main__":
    async def test_run():
        scraper = DrScraper()
        # D&R'da hem kitapları hem elektroniği test edebiliriz
        results = await scraper.search_products("harry potter")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())