import asyncio
import urllib.parse
import re
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class A101Scraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="A101 Ekstra",
            base_url="https://www.a101.com.tr",
        )

    # 🔥 MİMARİ TEMİZLİK: Eski "normalize_turkish" fonksiyonunu kökünden sildik!

    async def search_products(self, query: str) -> List[Product]:
        products = []
        formatted_query = urllib.parse.quote_plus(query.strip())
        search_url = f"{self.base_url}/list/?search_text={formatted_query}"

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

                # 1. ADIM: Doğrudan Arama Sayfasına Git
                print(f"[{self.store_name}] 🚀 Doğrudan arama sayfasına gidiliyor: {search_url}")
                await page.goto(search_url, wait_until="domcontentloaded", timeout=25000)
                await page.wait_for_timeout(2500)

                # 2. ADIM: COOKIEBOT KATİLİ
                print(f"[{self.store_name}] 🍪 Çerez pop-up'ı kontrol ediliyor ve kapatılıyor...")
                try:
                    cookie_btn = page.locator("#cybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll, button:has-text('Kabul Et'), button:has-text('Tümünü Kabul Et'), button[id*='cookie']").first
                    await cookie_btn.click(force=True, timeout=3000)
                    print(f"[{self.store_name}] ✅ Çerez sözleşmesi kabul edildi, sayfa buzdan çözüldü!")
                    await page.wait_for_timeout(1500)
                except Exception:
                    print(f"[{self.store_name}] ℹ️ Çerez pop-up'ı çıkmadı veya zaten kapalı.")

                # Ürünlerin React tarafından ekrana çizilmesini bekle
                await page.wait_for_timeout(3500)
                print(f"[{self.store_name}] 🌍 Ulaşılan gerçek URL: {page.url}")

                print(f"[{self.store_name}] 📜 Sayfa kaydırılıyor (Ürünler tetikleniyor)...")
                for _ in range(5):
                    await page.evaluate("window.scrollBy(0, 900)")
                    await page.wait_for_timeout(700)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")

            grid_links = soup.select("div[class*='product-card'] a, div[class*='product-item'] a, div[class*='card'] a, li[class*='product'] a, a[href*='-p-'], a[href*='/p/']")
            all_product_links = grid_links if grid_links else soup.select("a[href*='/elektronik/'], a[href*='/ev-yasam/'], a[href*='/market/'], a[href*='/gida/']")

            if not all_product_links:
                all_product_links = soup.find_all("a", href=True)

            print(f"[{self.store_name}] 🔍 İncelenen toplam potansiyel ürün linki: {len(all_product_links)}")
            
            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru Devrede!
            query_words = self.normalize_text(query).split()
            
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "cam", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu"]
            is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

            for idx, link_tag in enumerate(all_product_links):
                try:
                    raw_url = link_tag.get("href", "")
                    if any(x in raw_url for x in ["/list/?", "javascript:", "/sepet", "/giris", "/iletisim", "/magazalar", "cookie"]):
                        continue
                    direct_url = self.clean_url(raw_url)

                    card = (
                        link_tag.find_parent("div", class_=re.compile(r".*product.*|.*card.*|.*item.*|.*box.*", re.I))
                        or link_tag.find_parent("li")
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
                    if not product_name or len(product_name) < 4:
                        product_name = link_tag.get("title", "").strip()
                    if not product_name or len(product_name) < 4:
                        img = card.select_one("img[alt]")
                        if img: product_name = img["alt"].strip()

                    if not product_name or len(product_name) < 4:
                        continue

                    # 🔥 YENİ NESİL KESKİN NİŞANCI FİLTRESİ
                    normalized_title = self.normalize_text(product_name)
                    if not all(word in normalized_title for word in query_words):
                        continue
                        
                    # 🔥 AKSESUAR KALKANI
                    product_name_lower = product_name.lower()
                    if not is_accessory_search and any(bad_word in product_name_lower for bad_word in blacklist_accessories):
                        continue

                    # 🔥 STANDARTLAŞTIRILMIŞ MİMARİ FİYAT AVCISI (Upuzun Regex kodları silindi!)
                    clean_price_val = self.extract_smart_price(card)
                    
                    if clean_price_val < 5:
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
        scraper = A101Scraper()
        # A101 Ekstra'nın kralı olduğu ürün: Kamp Sandalyesi
        results = await scraper.search_products("Kamp Sandalyesi")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())