import asyncio
import urllib.parse
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class AkakceScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="Akakçe",
            base_url="https://www.akakce.com",
        )

    async def search_products(self, query: str) -> List[Product]:
        products = []
        formatted_query = urllib.parse.quote_plus(query.strip())
        search_url = f"{self.base_url}/arama/?q={formatted_query}"

        print(f"[{self.store_name}] 🛡️ İnsan Akışı ile arama başlatılıyor...")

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

                # 1. Ana Sayfa Oturumu
                print(f"[{self.store_name}] 🏠 Ana sayfadan oturum çerezi alınıyor...")
                await page.goto(self.base_url, wait_until="domcontentloaded", timeout=15000)
                await page.wait_for_timeout(1500)

                # 2. Arama Yapma
                print(f"[{self.store_name}] ⌨️ '{query}' aranıyor...")
                try:
                    search_input = page.locator("input#q, input[name='q'], input[placeholder*='ara']").first
                    await search_input.fill(query)
                    await page.wait_for_timeout(500)
                    await search_input.press("Enter")
                except Exception:
                    await page.goto(search_url, wait_until="domcontentloaded", timeout=15000)

                await page.wait_for_timeout(3500)

                # Lazy load scroll
                for _ in range(3):
                    await page.evaluate("window.scrollBy(0, 800)")
                    await page.wait_for_timeout(600)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")

            # Akakçe liste elemanları
            product_cards = (
                soup.select("ul.pl_v8 li")
                or soup.select(".list-ul li")
                or soup.select("li[class*='pl_']")
                or soup.select("div[class*='product-item']")
            )

            # Evrensel Plan B
            if not product_cards:
                print(f"[{self.store_name}] ⚠️ Standart class bulunamadı! Plan B devrede...")
                all_links = soup.find_all("a", href=True)
                product_cards = []
                for a in all_links:
                    href = a["href"]
                    if ".html" in href and "fiyati" in href:
                        parent_box = a.find_parent("li") or a.find_parent("div")
                        if parent_box and parent_box not in product_cards:
                            product_cards.append(parent_box)

            print(f"[{self.store_name}] 🔍 İncelenen potansiyel ürün: {len(product_cards)}")

            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru Devrede!
            query_words = self.normalize_text(query).split()
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "cam", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu"]
            is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

            for card in product_cards[:15]:
                try:
                    link_tag = card.select_one("a[href*='.html']") or card.select_one("a")
                    if not link_tag or "href" not in link_tag.attrs:
                        continue
                    raw_url = link_tag["href"]
                    if ".html" not in raw_url or any(x in raw_url for x in ["/arama", "javascript:"]):
                        continue
                    direct_url = self.clean_url(raw_url)

                    name_tag = (
                        card.select_one("h3")
                        or card.select_one(".pn_v8")
                        or card.select_one("span[class*='title']")
                        or link_tag
                    )
                    product_name = name_tag.text.strip() if name_tag else ""
                    if not product_name or len(product_name) < 5:
                        product_name = link_tag.get("title", "").strip()
                        if not product_name or len(product_name) < 5:
                            continue

                    # 🔥 YENİ NESİL KESKİN NİŞANCI FİLTRESİ
                    normalized_title = self.normalize_text(product_name)
                    if not all(word in normalized_title for word in query_words):
                        continue

                    # 🔥 AKSESUAR KALKANI
                    product_name_lower = product_name.lower()
                    if not is_accessory_search and any(bad_word in product_name_lower for bad_word in blacklist_accessories):
                        continue

                    # 🔥 STANDARTLAŞTIRILMIŞ MİMARİ FİYAT AVCISI (Eski Regex kodları çöpe atıldı!)
                    clean_price_val = self.extract_smart_price(card)
                    
                    if clean_price_val < 10 or not direct_url:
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
        scraper = AkakceScraper()
        results = await scraper.search_products("iPhone 15")
        print(f"✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "-"*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())