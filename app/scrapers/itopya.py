import asyncio
import urllib.parse
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class ItopyaScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="İtopya",
            base_url="https://www.itopya.com",
        )

    async def search_products(self, query: str) -> List[Product]:
        products = []

        print(f"[{self.store_name}] 🛡️ İnsan Taklidi ve BaseScraper Mimarisi devrede...")

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True,
                    args=[
                        "--disable-blink-features=AutomationControlled", 
                        "--no-sandbox",
                        "--disable-infobars",
                        "--window-size=1920,1080"
                    ],
                )
                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                    viewport={"width": 1920, "height": 1080},
                    locale="tr-TR",
                    timezone_id="Europe/Istanbul"
                )
                page = await context.new_page()

                await page.add_init_script("""
                    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                    window.chrome = { runtime: {} };
                    Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4] });
                    Object.defineProperty(navigator, 'languages', { get: () => ['tr-TR', 'tr', 'en-US', 'en'] });
                """)

                print(f"[{self.store_name}] 🏠 İtopya ana sayfasına gidiliyor...")
                await page.goto(self.base_url, wait_until="commit", timeout=60000)
                await page.wait_for_timeout(6000)

                await page.keyboard.press("Escape")
                await page.evaluate("""
                    document.body.style.setProperty('overflow', 'visible', 'important');
                    const overlays = document.querySelectorAll('.modal, .cookie-policy, [class*="popup"], [class*="kampanya"]');
                    overlays.forEach(el => el.remove());
                """)

                print(f"[{self.store_name}] ⌨️ Arama kutusu aranıyor ve '{query}' yazılıyor...")
                try:
                    search_input = page.locator("input[placeholder*='Anahtar' i], input#search, .search-input, input[type='text']").first
                    await search_input.click(timeout=5000)
                    await page.wait_for_timeout(500)
                    await search_input.fill(query)
                    await page.wait_for_timeout(500)
                    await search_input.press("Enter")
                except Exception as e:
                    print(f"[{self.store_name}] ❌ Arama kutusu bulunamadı!")
                    await browser.close()
                    return []

                print(f"[{self.store_name}] ⏳ Sonuçların yüklenmesi bekleniyor...")
                await page.wait_for_timeout(5000)

                rendered_html = await page.content()
                
                if "404" in rendered_html and "ulaşılamıyor" in rendered_html.lower():
                    print(f"[{self.store_name}] 🚫 404 HATASI YAKALANDI! Arama iptal edildi.")
                    await browser.close()
                    return []

                print(f"[{self.store_name}] 📜 Derin kaydırma yapılıyor...")
                for _ in range(5):
                    await page.evaluate("window.scrollBy(0, 800)")
                    await page.wait_for_timeout(1000)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")

            product_cards = soup.select(".product-block, .sgf-searchandising-card, .product, .product-list-item")

            if not product_cards:
                print(f"[{self.store_name}] ❌ Hiçbir ürün kartı yakalanamadı.")
                return products
                
            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru Devrede!
            query_words = self.normalize_text(query).split()
            # İtopya'ya özel IT (Donanım) spam kelimeleri (macun, termal vb.) de eklendi
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "cam", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu", "macun", "termal"]
            is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

            for idx, card in enumerate(product_cards[:25]):
                try:
                    link_tag = card.select_one("a[href*='/urun/']") or card.select_one("a[href]")
                    if not link_tag: continue
                        
                    raw_url = link_tag.get("href", "")
                    if any(x in raw_url.lower() for x in ["javascript:", "sepet", "giris"]): continue
                        
                    direct_url = self.clean_url(raw_url)
                    if not direct_url.startswith("http"):
                        direct_url = f"{self.base_url}{direct_url}" if direct_url.startswith("/") else f"{self.base_url}/{direct_url}"

                    name_tag = card.select_one("h3, h4, .product-name, [title]") or link_tag
                    product_name = name_tag.text.strip() if name_tag else ""
                    if len(product_name) < 5: product_name = link_tag.get("title", "").strip()
                    if len(product_name) < 5: continue

                    card_text = card.get_text(" ", strip=True).lower()
                    if any(x in card_text for x in ["stokta yok", "tükendi", "yakında"]):
                        continue

                    # 🔥 YENİ NESİL KESKİN NİŞANCI FİLTRESİ
                    normalized_title = self.normalize_text(product_name)
                    if not all(word in normalized_title for word in query_words):
                        continue

                    # 🔥 AKSESUAR KALKANI
                    product_name_lower = product_name.lower()
                    if not is_accessory_search and any(bad_word in product_name_lower for bad_word in blacklist_accessories):
                        continue

                    # 🔥 STANDARTLAŞTIRILMIŞ FİYAT AVCISI (Eski döngü temizlendi)
                    clean_price_val = self.extract_smart_price(card)

                    if clean_price_val < 10 or any(p.direct_url == direct_url for p in products): 
                        continue

                    products.append(Product(
                        product_name=product_name, price=clean_price_val, currency="TRY",
                        store_name=self.store_name, direct_url=direct_url, in_stock=True
                    ))
                    print(f"[{self.store_name}] ✅ EKLENDİ: {product_name[:40]}... | {clean_price_val} TL")
                except Exception:
                    continue

        except Exception as e:
            print(f"[{self.store_name}] ❌ Hata: {str(e)}")

        return products

if __name__ == "__main__":
    async def test_run():
        scraper = ItopyaScraper()
        results = await scraper.search_products("monitör") 
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())