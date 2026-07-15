import asyncio
import urllib.parse
import re
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class TurkcellScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="Turkcell Pasaj",
            base_url="https://www.turkcell.com.tr",
        )

    # 🔥 MİMARİ TEMİZLİK: Eski "normalize_turkish" fonksiyonunu kökünden sildik!

    async def search_products(self, query: str) -> List[Product]:
        products = []
        formatted_query = urllib.parse.quote_plus(query.strip())
        search_url = f"{self.base_url}/pasaj/search?qx={formatted_query}"

        print(f"[{self.store_name}] 🛡️ Bot koruması aşılıyor ve ürünler bekleniyor...")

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

                print(f"[{self.store_name}] 🚀 Arama sayfasına ışınlanıyor: {search_url}")
                await page.goto(search_url, wait_until="domcontentloaded", timeout=60000)
                
                try:
                    cookie_btn = page.locator("button:has-text('Kabul Et'), button:has-text('Tümünü Kabul Et'), .cookie-close").first
                    await cookie_btn.click(force=True, timeout=2000)
                except Exception:
                    pass

                print(f"[{self.store_name}] ⏳ Arama Sonuçlarının yüklenmesi bekleniyor...")
                try:
                    await page.wait_for_selector(".product, .m-grid-col-4, a.m-p-pc-new", timeout=12000)
                except Exception:
                    pass

                print(f"[{self.store_name}] 📜 Gizli ürünler için derin kaydırma yapılıyor...")
                for _ in range(8):
                    await page.keyboard.press("PageDown")
                    await page.wait_for_timeout(800)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")

            product_cards = soup.select(".product, .m-grid-col-4, a.m-p-pc-new, div[class*='ProductCard']")

            if not product_cards:
                print(f"[{self.store_name}] ❌ Hiçbir ürün kartı yakalanamadı. (Sayfa HTML'i boş döndü)")
                return products

            print(f"[{self.store_name}] 🔍 Yakalanan POTANSİYEL ürün kartı: {len(product_cards)}")
            
            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru Devrede!
            query_words = self.normalize_text(query).split()
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "cam", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu"]
            is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

            for card in product_cards[:25]:
                try:
                    if card.name == "a" and card.has_attr("href"):
                        link_tag = card
                    else:
                        link_tag = card.select_one("a[href]")
                        
                    if not link_tag:
                        continue
                        
                    raw_url = link_tag.get("href", "")
                    if any(x in raw_url.lower() for x in ["javascript:", "/sepet", "/giris", "/iletisim"]):
                        continue
                        
                    direct_url = self.clean_url(raw_url)
                    if direct_url.startswith("/"):
                        direct_url = f"{self.base_url}{direct_url}"

                    product_name = ""
                    if link_tag.get("data-product-name"):
                        product_name = link_tag.get("data-product-name").strip()
                    elif link_tag.get("title"):
                        product_name = link_tag.get("title").strip()
                        
                    if not product_name or len(product_name) < 5:
                        name_tag = card.select_one("h3, h2, h4, .m-p-pc-new__body")
                        if name_tag:
                            product_name = name_tag.get_text(separator=" ", strip=True)

                    if not product_name or len(product_name) < 5:
                        continue

                    # 🔥 YENİ NESİL KESKİN NİŞANCI FİLTRESİ
                    normalized_title = self.normalize_text(product_name)
                    if not all(word in normalized_title for word in query_words):
                        continue
                        
                    # 🔥 AKSESUAR KALKANI
                    if not is_accessory_search and any(bad_word in normalized_title for bad_word in blacklist_accessories):
                        continue

                    # 🔥 ZEHİRLİ ESKİ FİYATI SİL
                    toxic_old_prices = card.select("[class*='old-price-group'], .m-price-old, del")
                    for toxic in toxic_old_prices:
                        toxic.decompose()

                    clean_price_val = 0.0
                    price_text = ""

                    # Arka Kapıdan Fiyat Çekme (Korunan Zeki Taktik)
                    info_div = card.select_one(".google-analytics-device-informations")

                    if info_div and info_div.get("data-unit-sale-price"):
                        price_text = info_div.get("data-unit-sale-price", "").strip()
                    else:
                        price_tag = card.select_one(".m-p-pc-new__price, .m-price, .cash-price")
                        if price_tag:
                            price_text = price_tag.get_text(separator=" ", strip=True)

                    if price_text:
                        clean_price_val = self.clean_price(price_text)

                    # Arka kapı başarısız olursa akıllı motora devret
                    if clean_price_val < 10:
                        clean_price_val = self.extract_smart_price(card)

                    if clean_price_val < 10 or any(p.direct_url == direct_url for p in products):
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
        scraper = TurkcellScraper()
        results = await scraper.search_products("Airpods")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())