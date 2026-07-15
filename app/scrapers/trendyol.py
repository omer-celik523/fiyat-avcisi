import asyncio
import urllib.parse
import re
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class TrendyolScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="Trendyol",
            base_url="https://www.trendyol.com",
        )

    async def search_products(self, query: str) -> List[Product]:
        products = []
        formatted_query = urllib.parse.quote_plus(query.strip())
        search_url = f"{self.base_url}/sr?q={formatted_query}"

        print(f"[{self.store_name}] 🛡️ Bot koruması aşılıyor...")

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
                await page.goto(search_url, wait_until="domcontentloaded", timeout=15000)

                print(f"[{self.store_name}] ⏳ React altyapısının ürünleri ekrana basması bekleniyor...")
                try:
                    await page.wait_for_selector("a.product-card, .p-card-wrppr, [data-testid='product-card']", timeout=12000)
                except Exception:
                    pass

                print(f"[{self.store_name}] 📜 Ürünlerin yüklenmesi için organik sayfa kaydırma başlatıldı...")
                for _ in range(8):
                    await page.keyboard.press("PageDown")
                    await page.wait_for_timeout(800)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")

            product_cards = soup.select("a.product-card, [data-testid='product-card'], .p-card-wrppr, .product-card-container")

            if not product_cards:
                print(f"[{self.store_name}] ❌ Hiçbir ürün kartı yakalanamadı.")
                return products

            print(f"[{self.store_name}] 🔍 Yakalanan GERÇEK Trendyol ürün kartı: {len(product_cards)}")
            
            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru Devrede!
            query_words = self.normalize_text(query).split()
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu"]
            
            # 🔥 GIDA KALKANI
            is_food_search = any(food_word in self.normalize_text(query) for food_word in ["balık", "balik", "ton", "yag", "zeytin", "peynir", "makarna", "gida", "bakliyat", "sut", "ulker", "çikolata", "eti", "gurme", "bisküvi", "gofret", "kraker", "cips", "camsil", "deterjan", "buzdolabı", "bosch"])
            if not is_food_search:
                blacklist_accessories.append("cam")

            is_accessory_search = any(acc in self.normalize_text(query) for acc in blacklist_accessories)

            for card in product_cards[:25]:
                try:
                    if card.name == "a" and card.has_attr("href"):
                        link_tag = card
                    else:
                        link_tag = card.select_one("a[href]")
                        
                    if not link_tag:
                        continue
                        
                    raw_url = link_tag.get("href", "")
                    if any(x in raw_url.lower() for x in ["javascript:", "/sepet", "/giris"]):
                        continue
                        
                    direct_url = self.clean_url(raw_url)
                    if direct_url.startswith("/"):
                        direct_url = f"https://www.trendyol.com{direct_url}"

                    # 🔥 MARKA VE İSİM BİRLEŞTİRME
                    brand_tag = card.select_one(".prdct-desc-cntnr-ttl")
                    name_tag = card.select_one(".prdct-desc-cntnr-name")
                    
                    product_name = ""
                    if brand_tag and name_tag:
                        product_name = f"{brand_tag.text.strip()} {name_tag.text.strip()}"
                    elif name_tag:
                        product_name = name_tag.text.strip()
                    else:
                        title_tag = card.select_one("h2.title, [class*='info-wrapper'] h2")
                        if title_tag:
                            product_name = title_tag.get_text(separator=" ", strip=True)
                        elif link_tag.get("title"):
                            product_name = link_tag.get("title", "").strip()

                    if not product_name or len(product_name) < 5:
                        continue

                    # 🔥 KESKİN NİŞANCI FİLTRESİ
                    normalized_title = self.normalize_text(product_name)
                    if not all(word in normalized_title for word in query_words):
                        continue

                    # 🔥 AKSESUAR KALKANI
                    if not is_accessory_search and any(bad_word in normalized_title for bad_word in blacklist_accessories):
                        continue

                    # 🔥 MUCİZE DÜZELTME 5: KUPON, %15 İNDİRİM, KG FİYATI VE ESKİ FİYATLARIN TAM İMHASI
                    clean_price_val = 0.0
                    
                    # 1. Adım: Zehirli elementleri listeye ekle ve DOM'dan tamamen sök!
                    # Özellikle .promotion-labels ve [class*='coupon'] eklenerek o "1515" sızıntısı kalıcı olarak kapatıldı.
                    toxic_elements = card.select(
                        ".strikethrough-price, [data-testid='strikethrough-price'], "
                        ".prc-box-orgnl, .old-price, "
                        ".unit, .unit-price, span[class*='unit'], "
                        ".campaign-price-info, .product-stamp, .campaign-badge, "
                        ".promotion-labels, .promotion-label, [class*='promotion'], "
                        "[class*='badge'], [class*='campaign'], .discount-text, "
                        ".coupon-wrapper, [class*='coupon'], .label-wrapper"
                    )
                    for toxic in toxic_elements:
                        toxic.decompose()

                    # 2. Adım: Etrafındaki bütün "%15" veya "10 TL" yazıları temizlenmiş, geriye sadece saf fiyatı kalmış etiketi bul!
                    price_tag = card.select_one(".new-price, .prc-box-dscntd, .sale-price, [data-testid='sale-price'], .prc-box-sllng, .product-card-price")
                    
                    if price_tag:
                        # İşimizi şansa bırakmıyoruz, regex ile sadece "TL" geçen bölümü cımbızlıyoruz
                        matches = re.findall(r"(\d{1,3}(?:\.\d{3})*(?:,\d{2})?)\s*(?:TL|₺)", price_tag.get_text(separator=" ", strip=True), re.IGNORECASE)
                        if matches:
                            prices = [self.clean_price(m) for m in matches if self.clean_price(m) > 2]
                            if prices:
                                clean_price_val = min(prices)
                        else:
                            clean_price_val = self.clean_price(price_tag.text)
                            
                    # 3. Adım: Tüm denemelere rağmen boş kalırsa eski zeki motorumuza devret
                    if clean_price_val < 2:
                        clean_price_val = self.extract_smart_price(card)

                    if clean_price_val < 2 or any(p.direct_url == direct_url for p in products):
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
                    
                    print(f"[{self.store_name}] ✅ EKLENDİ: {product_name[:40]}... | {clean_price_val} TL")
                    
                except Exception:
                    continue

        except Exception as e:
            print(f"[{self.store_name}] ❌ Hata: {str(e)}")

        return products


if __name__ == "__main__":
    async def test_run():
        scraper = TrendyolScraper()
        # %15 Tuzağını kuran Camsil Testi!
        results = await scraper.search_products("COD-EX Camsil")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())