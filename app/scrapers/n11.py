import asyncio
import urllib.parse
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class N11Scraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="n11",
            base_url="https://www.n11.com",
        )

    # 🔥 MİMARİ TEMİZLİK: Eski "normalize_turkish" fonksiyonunu kökünden sildik!

    async def search_products(self, query: str) -> List[Product]:
        products = []
        
        # 🔥 MUCİZE DÜZELTME: Hem boşlukları '+' yapıyoruz, 
        # Hem de '&pg=1' ekleyerek n11'in bizi 2 ürünlük vitrin sayfasına yönlendirmesini YASAKLIYORUZ!
        formatted_query = urllib.parse.quote_plus(query.strip())
        search_url = f"{self.base_url}/arama?q={formatted_query}&pg=1"

        print(f"[{self.store_name}] 🚀 Doğrudan arama sayfasına gidiliyor: {search_url}")

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True,
                    args=["--disable-blink-features=AutomationControlled", "--no-sandbox"]
                )
                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                    viewport={"width": 1440, "height": 900}
                )
                page = await context.new_page()

                await page.add_init_script("""
                    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                """)

                await page.goto(search_url, wait_until="domcontentloaded", timeout=60000)
                await page.wait_for_timeout(3000)

                # Resimlerin ve fiyatların yüklenmesi için aşağı kaydırma
                for _ in range(5):
                    await page.evaluate("window.scrollBy(0, 800)")
                    await page.wait_for_timeout(1000)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")

            # 🔥 MUCİZE DÜZELTME 2: SOL MENÜ TUZAĞINI İPTAL ET!
            # Sadece "column" veya "product-item" class'ına sahip gerçek ürün kartlarını al
            product_cards = soup.select("li.column, div.product-item, a.product-item")

            print(f"[{self.store_name}] 🔍 Bulunan gerçek ürün kartı sayısı: {len(product_cards)}")
            
            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru Devrede!
            query_words = self.normalize_text(query).split()
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "cam", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu"]
            is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

            for card in product_cards[:25]:
                try:
                    # Linki bul (Eğer kartın kendisi a etiketi ise onu al, değilse içindeki linki bul)
                    link_tag = card if card.name == "a" else card.select_one("a.plink, a[href*='/urun/']")
                    if not link_tag or "href" not in link_tag.attrs:
                        continue
                        
                    raw_url = link_tag.get("href", "")
                    direct_url = self.clean_url(raw_url)

                    # Başlığı bul
                    name_tag = card.select_one("h3.productName, h2.product-item-title, h3.title")
                    product_name = name_tag.text.strip() if name_tag else link_tag.get("title", "").strip()
                    
                    if len(product_name) < 3:
                        product_name = card.get_text(separator=" ").strip()[:50]

                    # 🔥 YENİ NESİL KESKİN NİŞANCI FİLTRESİ
                    normalized_title = self.normalize_text(product_name)
                    if not all(word in normalized_title for word in query_words):
                        continue

                    # 🔥 AKSESUAR KALKANI
                    product_name_lower = product_name.lower()
                    if not is_accessory_search and any(bad_word in product_name_lower for bad_word in blacklist_accessories):
                        continue

                    # BASE_SCRAPER'DAKİ O GÜÇLÜ FİYAT MOTORUNU ÇAĞIR
                    clean_price_val = self.extract_smart_price(card)
                    
                    # 10 TL altı gereksiz veya hatalı (menü artığı) kısımları engelle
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
        scraper = N11Scraper()
        results = await scraper.search_products("iPhone 15")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())