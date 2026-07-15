import asyncio
import urllib.parse
import re
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class VatanScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="Vatan Bilgisayar",
            base_url="https://www.vatanbilgisayar.com",
        )

    # 🔥 MİMARİ TEMİZLİK: Eski "normalize_turkish" fonksiyonunu kökünden sildik!

    async def search_products(self, query: str) -> List[Product]:
        products = []
        
        # CRITICAL HAMLE: Vatan Bilgisayar boşlukları tire (-) yapar ve klasör gibi arar!
        hyphenated_query = query.strip().replace(" ", "-")
        formatted_query = urllib.parse.quote(hyphenated_query)
        search_url = f"{self.base_url}/arama/{formatted_query}/"

        print(f"[{self.store_name}] 🛡️ Bot koruması ve Vatan altyapısı aşılıyor...")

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

                # 1. ADIM: Güvenlik çerezlerini almak için ana sayfaya gir
                print(f"[{self.store_name}] 🏠 Ana sayfaya giriliyor...")
                await page.goto(self.base_url, wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(2500)

                # COOKIE KATİLİ
                try:
                    cookie_btn = page.locator("button:has-text('Kabul Et'), button:has-text('Tümünü Kabul Et'), button[id*='cookie'], #cookie-acknowledge").first
                    await cookie_btn.click(force=True, timeout=2500)
                    await page.wait_for_timeout(500)
                except Exception:
                    pass

                # 2. ADIM: GERÇEK ARAMA KUTUSUNU KULLAN
                print(f"[{self.store_name}] ⌨️ Arama çubuğuna '{query}' yazılıyor...")
                try:
                    search_input = page.locator("#navbar-search-input, input[placeholder*='ara' i], input[placeholder*='Ara'], input[id*='search' i], input[class*='search' i]").first
                    await search_input.click(force=True, timeout=5000)
                    await page.wait_for_timeout(500)
                    
                    try:
                        await search_input.press_sequentially(query, delay=100)
                    except AttributeError:
                        await search_input.fill(query)

                    await page.wait_for_timeout(800)
                    await search_input.press("Enter")
                    await page.wait_for_timeout(3500)
                    
                    # Eğer Enter yönlendirmesi çalışmadıysa Plan B: Tireli URL'e doğrudan ışınlan!
                    if page.url == self.base_url or "/arama" not in page.url:
                        print(f"[{self.store_name}] 🚀 Doğrudan tireli arama linkine ışınlanıyor: {search_url}")
                        await page.goto(search_url, wait_until="domcontentloaded", timeout=25000)
                except Exception as e:
                    print(f"[{self.store_name}] ⚠️ Arama çubuğu kullanılamadı, doğrudan link deneniyor... ({e})")
                    await page.goto(search_url, wait_until="domcontentloaded", timeout=25000)

                await page.wait_for_timeout(4000)
                print(f"[{self.store_name}] 🌍 Arama sonrası ulaşılan gerçek URL: {page.url}")

                # 3. ADIM: RAFLARI KAYDIR (Vatan'ın lazy-load resimlerini ve fiyatlarını tetikle)
                print(f"[{self.store_name}] 📜 Raflar kaydırılıyor...")
                for _ in range(5):
                    await page.evaluate("window.scrollBy(0, 800)")
                    await page.wait_for_timeout(600)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")

            grid_links = soup.select(".product-list__item a, .product-card a, .wrapper-product--list-page a, div[class*='product-list'] a, a[class*='product-list__link']")
            all_product_links = grid_links if grid_links else soup.find_all("a", href=True)

            print(f"[{self.store_name}] 🔍 İncelenen potansiyel ürün linki: {len(all_product_links)}")
            
            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru Devrede!
            query_words = self.normalize_text(query).split()
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "cam", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu"]
            is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

            for idx, link_tag in enumerate(all_product_links):
                try:
                    raw_url = link_tag.get("href", "")
                    if any(x in raw_url for x in ["/arama/", "javascript:", "/sepet", "/giris", "/iletisim", "/magazalar", "cookie", "/katalog", "facebook", "twitter"]):
                        continue
                    direct_url = self.clean_url(raw_url)

                    # Ürün kartının tamamını kapsayan div'i bul
                    card = (
                        link_tag.find_parent("div", class_=re.compile(r".*product-list__item.*|.*product-card.*|.*product-item.*|.*card.*", re.I))
                        or link_tag.find_parent("li")
                        or link_tag.parent
                    )

                    name_tag = (
                        card.select_one(".product-list__product-name")
                        or card.select_one(".product-card__title")
                        or card.select_one("h3, h2, h4")
                        or card.select_one(".title")
                        or card.select_one(".name")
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

                    # YENİ SENIOR SİLAHIMIZLA FİYATI ÇEKİYORUZ!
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
                    
                    print(f"[{self.store_name}] ✅ EKLENDİ: {product_name[:40]}... | {clean_price_val} TL")

                except Exception:
                    continue

        except Exception as e:
            print(f"[{self.store_name}] ❌ Hata: {str(e)}")

        return products


if __name__ == "__main__":
    async def test_run():
        scraper = VatanScraper()
        results = await scraper.search_products("iPhone 15")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())