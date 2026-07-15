import asyncio
import urllib.parse
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class PttAvmScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="PttAVM",
            base_url="https://www.pttavm.com",
        )

    async def search_products(self, query: str) -> List[Product]:
        products = []
        formatted_query = urllib.parse.quote_plus(query.strip())
        search_url = f"{self.base_url}/arama?q={formatted_query}"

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

                print(f"[{self.store_name}] 🚀 Doğrudan arama sonuçlarına ışınlanıyor: {search_url}")
                await page.goto(search_url, wait_until="domcontentloaded", timeout=60000)
                await page.wait_for_timeout(5000)

                # Çerez uyarısını kapat (Ekranı engellememesi için)
                try:
                    cookie_btn = page.locator("button:has-text('Kabul Et'), button:has-text('ANLADIM')").first
                    await cookie_btn.click(force=True, timeout=2000)
                except Exception:
                    pass

                print(f"[{self.store_name}] 📜 Gizli ürünler için derin kaydırma yapılıyor...")
                for _ in range(8):
                    await page.keyboard.press("PageDown")
                    await page.wait_for_timeout(800)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")

            # 🔥 PttAVM GERÇEK LİNK AVCISI (-p- veya /urun/ içerenler)
            all_links = soup.select("a[href*='-p-'], a[href*='/urun/']")
            unique_links = []
            seen_hrefs = set()
            
            for tag in all_links:
                href = tag.get("href", "")
                if href and not any(x in href.lower() for x in ["/arama", "javascript:", "/sepet", "/giris"]):
                    if href not in seen_hrefs:
                        seen_hrefs.add(href)
                        unique_links.append(tag)

            if not unique_links:
                print(f"[{self.store_name}] ❌ Hiçbir ürün linki yakalanamadı.")
                return products

            print(f"[{self.store_name}] 🔍 İncelenen TEKİL ürün linki: {len(unique_links)}")
            
            # 🔥 MİMARİ GÜÇ: Normalizasyon Motoru Devrede!
            query_words = self.normalize_text(query).split()
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "cam", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış", "stant", "tutucu"]
            is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

            for link_tag in unique_links:
                try:
                    raw_url = link_tag["href"]
                    direct_url = self.clean_url(raw_url)

                    # 🔥 KAPSAM SIZINTISI ÇÖZÜMÜ: PttAVM'de <a> etiketi zaten ürünün ta kendisidir!
                    card = link_tag

                    name_tag = (
                        card.select_one("h3")
                        or card.select_one("[class*='info_']")
                        or card.select_one(".product-list-name")
                        or link_tag
                    )
                    
                    product_name = name_tag.text.strip() if name_tag else ""
                    if not product_name or len(product_name) < 5:
                        product_name = link_tag.get("title", "").strip()
                    if not product_name or len(product_name) < 5:
                        img = card.select_one("img[alt]")
                        if img: product_name = img["alt"].strip()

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

                    # 🔥 YENİ AKILLI FİYAT AVCISI (Sadece o minik linkin içindeki yeşil Sepet Fiyatını okur)
                    clean_price_val = self.extract_smart_price(card)
                    
                    if clean_price_val < 10:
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


if __name__ == "__main__":
    async def test_run():
        scraper = PttAvmScraper()
        # Test için dil filtresini zorlayacak bir arama
        results = await scraper.search_products("koşu bandı")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())