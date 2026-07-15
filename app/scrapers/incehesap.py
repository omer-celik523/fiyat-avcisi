import asyncio
import urllib.parse
import json
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper

class IncehesapScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="İncehesap",
            base_url="https://www.incehesap.com",
        )

    async def search_products(self, query: str) -> List[Product]:
        products = []
        formatted_query = urllib.parse.quote_plus(query.strip())
        search_url = f"{self.base_url}/ara/?q={formatted_query}"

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

                print(f"[{self.store_name}] 🏠 Ana sayfaya giriliyor...")
                await page.goto(self.base_url, wait_until="domcontentloaded", timeout=15000)
                await page.wait_for_timeout(2000)

                print(f"[{self.store_name}] ⌨️ Arama çubuğuna '{query}' yazılıyor ve Enter'a basılıyor...")
                try:
                    search_input = page.locator("input[type='text'], input[placeholder*='ara'], input[placeholder*='Ara'], input[class*='search'], input[name*='q'], input[name*='search'], input[id*='search'], #search-input").first
                    await search_input.click(force=True)
                    await search_input.fill(query)
                    await page.wait_for_timeout(500)
                    await search_input.press("Enter")
                except Exception as e:
                    print(f"[{self.store_name}] ⚠️ Arama çubuğu kullanılamadı, doğrudan link deneniyor... ({e})")
                    await page.goto(search_url, wait_until="domcontentloaded", timeout=15000)

                await page.wait_for_timeout(4500)
                print(f"[{self.store_name}] 🌍 Arama sonrası ulaşılan gerçek URL: {page.url}")

                print(f"[{self.store_name}] 📜 Sayfa sonuna kadar kaydırılıyor (Tüm grid tetikleniyor)...")
                for _ in range(6):
                    await page.evaluate("window.scrollBy(0, 900)")
                    await page.wait_for_timeout(700)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")

            all_product_links = soup.select("a[href*='-fiyati-']")
            if not all_product_links:
                print(f"[{self.store_name}] ❌ Hiçbir ürün linki yakalanamadı.")
                return products

            unique_links = []
            seen_hrefs = set()
            for tag in all_product_links:
                href = tag.get("href", "")
                if href not in seen_hrefs:
                    seen_hrefs.add(href)
                    unique_links.append(tag)

            print(f"[{self.store_name}] 🔍 İncelenen tekil ürün linki: {len(unique_links)}")
            
            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru Devrede!
            query_words = self.normalize_text(query).split()
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "cam", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu"]
            is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

            for idx, link_tag in enumerate(unique_links):
                try:
                    raw_url = link_tag["href"]
                    if any(x in raw_url for x in ["/ara/", "javascript:", "/sepet", "/giris", "/blog"]):
                        continue
                    direct_url = self.clean_url(raw_url)

                    # 🔥 MUCİZE DÜZELTME: "Yorum (11)" Kirliliğini ve Fiyat Bozulmasını KÖKTEN çözüyoruz.
                    product_name = ""
                    clean_price_val = 0.0

                    # 1. Önce "Altın Madeni" JSON'u dene! (data-gaitm)
                    gaitm_data = link_tag.get("data-gaitm")
                    if gaitm_data:
                        try:
                            parsed = json.loads(gaitm_data)
                            product_name = parsed.get("item_name", "")
                            clean_price_val = float(parsed.get("price", 0.0))
                        except Exception:
                            pass

                    # 2. Eğer JSON bozuksa, güvenli başlık etiketlerine dön (Yazıları KESİNLİKLE alma)
                    if not product_name or len(product_name) < 5:
                        product_name = link_tag.get("title", "").strip() # En güvenli 2. yöntem
                        if not product_name:
                            name_el = link_tag.select_one("[itemprop='name']")
                            if name_el: product_name = name_el.text.strip()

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

                    # 3. Eğer fiyat JSON'dan gelmediyse, doğrudan doğru fiyat etiketini hedefle
                    if clean_price_val < 10:
                        price_el = link_tag.select_one("[itemprop='price']")
                        if price_el:
                            clean_price_val = self.clean_price(price_el.text)

                    # Hala 0 ise, en son çare akıllı motoru çalıştır (Sadece minik <a> etiketinin içinde)
                    if clean_price_val < 10:
                        clean_price_val = self.extract_smart_price(link_tag)
                        
                    # Yorum (11) gibi çöplere takılmasını engelle
                    if clean_price_val < 50:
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
                except Exception:
                    continue

        except Exception as e:
            print(f"[{self.store_name}] ❌ Hata: {str(e)}")

        return products

# Test bloğunu da en alta ekledim ki terminalden direkt çalıştırabilesin!
if __name__ == "__main__":
    async def test_run():
        scraper = IncehesapScraper()
        results = await scraper.search_products("oyuncu klavyesi")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())