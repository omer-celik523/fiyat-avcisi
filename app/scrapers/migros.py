import asyncio
import urllib.parse
import re
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class MigrosScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="Migros Sanal Market",
            base_url="https://www.migros.com.tr",
        )

    # 🔥 MİMARİ TEMİZLİK: Eski "normalize_turkish" fonksiyonunu kökünden sildik!

    async def search_products(self, query: str) -> List[Product]:
        products = []
        formatted_query = urllib.parse.quote_plus(query.strip())
        search_url = f"{self.base_url}/arama?q={formatted_query}"

        print(f"[{self.store_name}] 🛡️ Bot koruması ve Migros altyapısı aşılıyor...")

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
                await page.goto(self.base_url, wait_until="domcontentloaded", timeout=25000)
                await page.wait_for_timeout(2500)

                # COOKIE & MODAL KATİLİ
                print(f"[{self.store_name}] 🍪 Çerez pop-up'ları temizleniyor...")
                try:
                    cookie_btn = page.locator("button:has-text('Kabul Et'), button:has-text('Tümünü Kabul Et'), button[id*='cookie'], .cookie-accept-button").first
                    await cookie_btn.click(force=True, timeout=2500)
                except Exception:
                    pass

                try:
                    modal_close = page.locator(".modal-close, button[class*='close' i], button:has-text('Kapat'), button:has-text('Anladım'), .icon-close").first
                    await modal_close.click(force=True, timeout=2000)
                except Exception:
                    pass

                print(f"[{self.store_name}] ⌨️ Arama çubuğuna '{query}' yazılıyor...")
                try:
                    search_input = page.locator("input[placeholder*='ara' i], input[placeholder*='Ara'], input[placeholder*='ürün' i], input[type='search'], input[id*='search' i], input[class*='search' i]").first
                    await search_input.click(force=True, timeout=5000)
                    await search_input.fill(query)
                    await page.wait_for_timeout(500)
                    await search_input.press("Enter")
                    await page.wait_for_timeout(2500)
                    
                    if page.url == self.base_url or "arama" not in page.url and "q=" not in page.url:
                        search_btn = page.locator("button[class*='search' i], a[class*='search' i], .search-button, button:has-text('Ara')").first
                        await search_btn.click(force=True, timeout=3000)
                except Exception as e:
                    print(f"[{self.store_name}] ⚠️ Arama çubuğu kullanılamadı, doğrudan link deneniyor... ({e})")
                    await page.goto(search_url, wait_until="domcontentloaded", timeout=25000)

                await page.wait_for_timeout(4000)
                print(f"[{self.store_name}] 🌍 Arama sonrası ulaşılan gerçek URL: {page.url}")

                print(f"[{self.store_name}] 📜 Raflar kaydırılıyor...")
                for _ in range(5):
                    await page.evaluate("window.scrollBy(0, 800)")
                    await page.wait_for_timeout(600)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")

            grid_links = soup.select("sm-list-page-item a, div[class*='product-card'] a, div[class*='product-item'] a, div[class*='card'] a, a[href*='/p/'], a[href*='-p-']")
            all_product_links = grid_links if grid_links else soup.find_all("a", href=True)

            print(f"[{self.store_name}] 🔍 İncelenen potansiyel ürün linki: {len(all_product_links)}")
            
            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru Devrede!
            query_words = self.normalize_text(query).split()
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu"]
            
            # Gıda aramasıysa "cam" kelimesini karalisteden çıkar (Örn: Cam kavanozlar)
            is_food_search = any(food_word in self.normalize_text(query) for food_word in ["balık", "balik", "ton", "yag", "zeytin", "peynir", "makarna", "gida", "bakliyat", "sut", "cay", "şeker"])
            if not is_food_search:
                blacklist_accessories.append("cam")

            is_accessory_search = any(acc in self.normalize_text(query) for acc in blacklist_accessories)

            for idx, link_tag in enumerate(all_product_links):
                try:
                    raw_url = link_tag.get("href", "")
                    if any(x in raw_url for x in ["/arama", "javascript:", "/sepet", "/giris", "/iletisim", "/magazalar", "cookie", "/adres"]):
                        continue
                    direct_url = self.clean_url(raw_url)

                    card = (
                        link_tag.find_parent("div", class_=re.compile(r".*product.*|.*card.*|.*item.*|.*box.*", re.I))
                        or link_tag.find_parent("li")
                        or link_tag.find_parent("sm-list-page-item")
                        or link_tag.parent
                    )

                    name_tag = (
                        card.select_one("h3, h2")
                        or card.select_one("span[class*='title']")
                        or card.select_one(".name")
                        or card.select_one(".product-name")
                        or link_tag
                    )
                    product_name = name_tag.text.strip() if name_tag else ""
                    if not product_name or len(product_name) < 3:
                        product_name = link_tag.get("title", "").strip()
                    if not product_name or len(product_name) < 3:
                        img = card.select_one("img[alt]")
                        if img: product_name = img["alt"].strip()

                    if not product_name or len(product_name) < 3:
                        continue

                    # 🔥 YENİ NESİL KESKİN NİŞANCI FİLTRESİ
                    normalized_title = self.normalize_text(product_name)
                    if not all(word in normalized_title for word in query_words):
                        continue
                        
                    # 🔥 AKSESUAR KALKANI
                    if not is_accessory_search and any(bad_word in normalized_title for bad_word in blacklist_accessories):
                        continue

                    # 🔥 STANDARTLAŞTIRILMIŞ MİMARİ FİYAT AVCISI (Eski karmaşık Regex silindi!)
                    clean_price_val = self.extract_smart_price(card)
                    
                    if clean_price_val < 3:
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
        scraper = MigrosScraper()
        results = await scraper.search_products("ton balığı")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())