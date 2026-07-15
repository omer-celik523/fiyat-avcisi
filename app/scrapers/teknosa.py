import asyncio
import urllib.parse
import re
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class TeknosaScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="Teknosa",
            base_url="https://www.teknosa.com",
        )

    async def search_products(self, query: str) -> List[Product]:
        products = []
        formatted_query = urllib.parse.quote_plus(query.strip())
        search_url = f"{self.base_url}/arama/?s={formatted_query}"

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

                print(f"[{self.store_name}] 🚀 Doğrudan arama sonuçlarına ışınlanıyor...")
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

            # 🔥 MUCİZE DÜZELTME: Doğrudan altın madenini (data-product-price olan div'leri) hedefle!
            product_cards = soup.select("div[data-product-price], div#product-item, div.product-item")

            if not product_cards:
                # Yedek Senaryo
                all_product_links = soup.select("a[href*='-p-']")
                product_cards = [link.find_parent("div", class_=re.compile(r".*product-item.*|.*card.*|.*prd.*", re.I)) for link in all_product_links]
            
            # None'ları temizle
            product_cards = [card for card in product_cards if card]

            print(f"[{self.store_name}] 🔍 Yakalanan potansiyel ürün kartı: {len(product_cards)}")

            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru ve Kalkanlar Devrede!
            query_words = self.normalize_text(query).split()
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "cam", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu"]
            is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

            for idx, card in enumerate(product_cards[:25]):
                try:
                    # 1. URL ÇEKİMİ
                    direct_url = ""
                    raw_url = card.get("data-product-url") 
                    
                    if raw_url:
                        direct_url = self.clean_url(raw_url)
                    else:
                        link_tag = card.select_one("a[href*='-p-']") or card.select_one("a[href]")
                        if link_tag:
                            direct_url = self.clean_url(link_tag.get("href", ""))
                            
                    if not direct_url or any(x in direct_url for x in ["/arama", "javascript:", "/sepet"]):
                        continue

                    # 2. İSİM ÇEKİMİ (Doğrudan Data Attribute'dan)
                    product_name = card.get("data-product-name", "").strip()
                    
                    if not product_name or len(product_name) < 5:
                        name_tag = card.select_one(".prd-title, h3, span[class*='title']")
                        if name_tag: product_name = name_tag.text.strip()
                            
                    if not product_name or len(product_name) < 5:
                        continue

                    # 🔥 YENİ NESİL KESKİN NİŞANCI FİLTRESİ
                    normalized_title = self.normalize_text(product_name)
                    if not all(word in normalized_title for word in query_words):
                        continue

                    # 🔥 AKSESUAR KALKANI
                    if not is_accessory_search and any(bad_word in normalized_title for bad_word in blacklist_accessories):
                        continue

                    # 3. KUSURSUZ FİYAT ÇEKİMİ (Altın Madeni + Smart Price)
                    clean_price_val = 0.0
                    
                    # Öncelik Sırası: İndirimli Fiyat -> Sepet Fiyatı -> Normal Fiyat
                    raw_price = (
                        card.get("data-product-discounted-price") or 
                        card.get("data-price-with-discount") or 
                        card.get("data-product-actual-price") or 
                        card.get("data-product-price")
                    )
                    
                    if raw_price:
                        # Teknosa direkt olarak "3599.0" gibi formatta verdiği için Float çevrimi yeterli
                        clean_price_val = float(raw_price)
                        
                    # Eğer arka kapı kapalıysa eski Base Scraper zekamıza devreder
                    if clean_price_val <= 0:
                        clean_price_val = self.extract_smart_price(card)

                    if clean_price_val <= 0 or any(p.direct_url == direct_url for p in products):
                        continue

                    products.append(Product(
                        product_name=product_name,
                        price=clean_price_val,
                        currency="TRY",
                        store_name=self.store_name,
                        direct_url=direct_url,
                        in_stock=True,
                    ))
                    
                    print(f"[{self.store_name}] ✅ EKLENDİ: {product_name[:40]}... | {clean_price_val} TL")

                except Exception:
                    continue

        except Exception as e:
            print(f"[{self.store_name}] ❌ Hata: {str(e)}")

        return products


if __name__ == "__main__":
    async def test_run():
        scraper = TeknosaScraper()
        results = await scraper.search_products("blender")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())