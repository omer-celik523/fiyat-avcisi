import asyncio
import urllib.parse
import re
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class CiceksepetiScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="ÇiçekSepeti Extra",
            base_url="https://www.ciceksepeti.com",
        )

    async def search_products(self, query: str) -> List[Product]:
        products = []
        formatted_query = urllib.parse.quote_plus(query.strip())
        search_url = f"{self.base_url}/arama?query={formatted_query}"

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
                await page.wait_for_timeout(1500)

                print(f"[{self.store_name}] 🚀 Doğrudan arama sayfasına gidiliyor: {search_url}")
                await page.goto(search_url, wait_until="domcontentloaded", timeout=15000)
                await page.wait_for_timeout(4000)

                for _ in range(4):
                    await page.evaluate("window.scrollBy(0, 800)")
                    await page.wait_for_timeout(700)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")

            # 🔥 MUCİZE DÜZELTME: Linkleri değil, doğrudan ÇiçekSepeti'nin özel ürün kartlarını avla!
            product_cards = soup.select("[data-cs-product-box='true'], .products__item")
            
            if not product_cards:
                print(f"[{self.store_name}] ⚠️ Ürün kartı bulunamadı!")
                return products

            print(f"[{self.store_name}] 🔍 Yakalanan gerçek ürün kartı: {len(product_cards)}")
            
            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru Devrede!
            query_words = self.normalize_text(query).split()
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "cam", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu"]
            is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

            for card in product_cards[:25]:
                try:
                    # 1. URL'yi Bul (Kartın kendisi link ise href al, değilse içindeki linki bul)
                    if card.name == "a" and card.has_attr("href"):
                        raw_url = card["href"]
                    else:
                        link_tag = card.select_one("a[href]")
                        if not link_tag:
                            continue
                        raw_url = link_tag["href"]

                    if any(x in raw_url for x in ["/arama", "javascript:", "/sepet", "/giris"]):
                        continue
                        
                    direct_url = self.clean_url(raw_url)

                    # 2. Ürün Adını Bul
                    name_tag = (
                        card.select_one(".products__item-title")
                        or card.select_one("p.products__item-title")
                        or card.select_one("h3")
                        or card.select_one("[data-cs-pb-product-name]")
                    )
                    
                    product_name = name_tag.text.strip() if name_tag else ""
                    
                    if not product_name or len(product_name) < 5:
                        if card.name == "a":
                            product_name = card.get("title", "").strip()
                            
                    if not product_name or len(product_name) < 5:
                        img = card.select_one("img[alt]")
                        if img: product_name = img["alt"].strip()

                    if not product_name or len(product_name) < 5:
                        continue

                    # 🔥 YENİ NESİL KESKİN NİŞANCI FİLTRESİ (Normalizasyon ile)
                    normalized_title = self.normalize_text(product_name)
                    if not all(word in normalized_title for word in query_words):
                        continue

                    # 🔥 AKSESUAR KALKANI
                    product_name_lower = product_name.lower()
                    if not is_accessory_search and any(bad_word in product_name_lower for bad_word in blacklist_accessories):
                        continue

                    # 4. YENİ AKILLI FİYAT AVCISI (Sadece o minik kartın içine bakar, dışarı sızmaz)
                    clean_price_val = self.extract_smart_price(card)
                    
                    # 10 TL altındaki çöpleri veya 0 dönenleri engelle
                    if clean_price_val < 10:
                        continue
                        
                    # Aynı URL'den tekrar eklememek için kontrol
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
                except Exception:
                    continue

        except Exception as e:
            print(f"[{self.store_name}] ❌ Hata: {str(e)}")

        return products


if __name__ == "__main__":
    async def test_run():
        scraper = CiceksepetiScraper()
        # Test için normalizasyon filtresini zorlayacak bir arama
        results = await scraper.search_products("traş makinası")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())