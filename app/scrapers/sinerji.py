import asyncio
import urllib.parse
import re
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class SinerjiScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="Sinerji Bilgisayar",
            base_url="https://www.sinerji.gen.tr",
        )

    async def search_products(self, query: str) -> List[Product]:
        products = []

        print(f"[{self.store_name}] 🛡️ Bot koruması aşılıyor: İnsan Taklidi (Human Mimic) devrede...")

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True,
                    args=[
                        "--disable-blink-features=AutomationControlled", 
                        "--no-sandbox",
                        "--window-size=1440,900"
                    ],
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

                # 🔥 1. ADIM: Doğrudan ana sayfaya git (Arama linkine değil!)
                print(f"[{self.store_name}] 🏠 Ana sayfaya gidiliyor...")
                await page.goto(self.base_url, wait_until="domcontentloaded", timeout=60000)
                await page.wait_for_timeout(4000)

                # 🔥 2. ADIM: Pop-up'ları ana sayfadayken yok et
                print(f"[{self.store_name}] 🎯 Pop-up engelleri temizleniyor...")
                await page.keyboard.press("Escape")
                await page.wait_for_timeout(500)
                await page.evaluate("""
                    document.body.style.setProperty('overflow', 'visible', 'important');
                    document.documentElement.style.setProperty('overflow', 'visible', 'important');
                    const overlays = document.querySelectorAll('.modal, .modal-backdrop, .overlay, [class*="popup"], [class*="kampanya"], [style*="z-index: 99"]');
                    overlays.forEach(el => el.remove());
                """)
                await page.wait_for_timeout(1000)

                # 🔥 3. ADIM: İnsan gibi arama kutusuna yaz ve Enter'a bas
                print(f"[{self.store_name}] ⌨️ Arama kutusu aranıyor ve '{query}' yazılıyor...")
                try:
                    search_input = page.locator("input[name='q'], input[placeholder*='ara' i], input[type='text']").first
                    await search_input.click()
                    await page.wait_for_timeout(500)
                    await search_input.fill(query)
                    await page.wait_for_timeout(500)
                    await search_input.press("Enter")
                except Exception as e:
                    print(f"[{self.store_name}] ❌ Arama kutusu bulunamadı, zorunlu URL yönlendirmesi deneniyor...")
                    formatted_query = urllib.parse.quote(query.strip())
                    await page.goto(f"{self.base_url}/arama?q={formatted_query}", wait_until="domcontentloaded")

                await page.wait_for_timeout(5000)

                print(f"[{self.store_name}] 📜 Derin kaydırma yapılıyor...")
                for _ in range(6):
                    await page.evaluate("window.scrollBy(0, 800)")
                    await page.wait_for_timeout(1000)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")

            product_cards = []
            potential_cards = soup.select("article, .product-item, .item, .product, div[class*='ProductCard']")
            
            if potential_cards:
                product_cards = potential_cards
            else:
                all_links = soup.find_all("a", href=True)
                for a in all_links:
                    if "-p-" in a["href"] or "-u-" in a["href"]:
                        parent_div = a.find_parent("div", class_=re.compile(r"product|item|card|col-", re.I))
                        if not parent_div:
                            parent_div = a.parent.parent.parent 
                        if parent_div and parent_div not in product_cards:
                            product_cards.append(parent_div)

            if not product_cards:
                print(f"[{self.store_name}] ❌ Hiçbir ürün kartı yakalanamadı.")
                return products

            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru Devrede!
            query_words = self.normalize_text(query).split()
            
            # 🔥 SİNERJİ ÖZEL AKSESUAR KALKANI (Macun, Braket, Çevirici eklendi)
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "cam", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu", "macun", "termal", "braket", "çevirici"]
            is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

            for idx, card in enumerate(product_cards[:25]):
                try:
                    link_tag = card.select_one("a[href*='-p-']") or card.select_one("a[href*='-u-']") or card.select_one("a[href]")
                    if not link_tag: continue
                        
                    raw_url = link_tag.get("href", "")
                    if any(x in raw_url for x in ["javascript:", "/sepet", "/giris", "kategori"]): continue
                        
                    direct_url = self.clean_url(raw_url)
                    if not direct_url.startswith("http"):
                        direct_url = f"{self.base_url}{direct_url}" if direct_url.startswith("/") else f"{self.base_url}/{direct_url}"

                    name_tag = card.select_one("h2, h3, h4, .title, [class*='name']") or link_tag
                    product_name = name_tag.text.strip() if name_tag else ""
                    if len(product_name) < 5: product_name = link_tag.get("title", "").strip()
                    if len(product_name) < 5: continue
                        
                    card_text = card.get_text(" ", strip=True).lower()
                    if any(x in card_text for x in ["stokta yok", "tükendi", "temin edilemiyor"]):
                        continue

                    # 🔥 YENİ NESİL KESKİN NİŞANCI FİLTRESİ
                    normalized_title = self.normalize_text(product_name)
                    if not all(word in normalized_title for word in query_words):
                        continue

                    # 🔥 AKSESUAR KALKANI
                    if not is_accessory_search and any(bad_word in normalized_title for bad_word in blacklist_accessories):
                        continue

                    # 🔥 STANDARTLAŞTIRILMIŞ FİYAT AVCISI
                    clean_price_val = self.extract_smart_price(card)
                    
                    if clean_price_val < 10 or any(p.direct_url == direct_url for p in products): 
                        continue

                    products.append(Product(
                        product_name=product_name, price=clean_price_val, currency="TRY",
                        store_name=self.store_name, direct_url=direct_url, in_stock=True
                    ))
                except Exception:
                    continue

        except Exception as e:
            print(f"[{self.store_name}] ❌ Hata: {str(e)}")

        return products


if __name__ == "__main__":
    async def test_run():
        scraper = SinerjiScraper()
        results = await scraper.search_products("Ryzen 5")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())