import asyncio
import urllib.parse
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class MediaMarktScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="MediaMarkt",
            base_url="https://www.mediamarkt.com.tr",
        )

    async def search_products(self, query: str) -> List[Product]:
        products = []
        formatted_query = urllib.parse.quote_plus(query.strip())
        search_url = f"{self.base_url}/tr/search.html?query={formatted_query}"

        print(f"[{self.store_name}] 🛡️ Mikro-Cerrahi ve 'Dil Normalizasyon' Motoru Devrede...")

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True, 
                    args=[
                        "--disable-blink-features=AutomationControlled", 
                        "--no-sandbox",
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
                """)

                print(f"[{self.store_name}] 🏠 MediaMarkt ana sayfasına giriliyor...")
                await page.goto(self.base_url, wait_until="domcontentloaded", timeout=60000)
                await page.wait_for_timeout(3000)

                try:
                    cookie_btn = page.locator("button:has-text('Kabul Et'), #pwa-consent-layer-accept-all-button").first
                    if await cookie_btn.is_visible(timeout=2000):
                        await cookie_btn.click(force=True)
                except Exception:
                    pass

                print(f"[{self.store_name}] ⌨️ '{query}' aranıyor...")
                try:
                    search_input = page.locator("input[type='search'], input[placeholder*='Ara'], input[name='query'], #search-form-input").first
                    await search_input.click(timeout=5000)
                    await page.wait_for_timeout(500)
                    await search_input.fill(query)
                    await page.wait_for_timeout(1000)
                    await search_input.press("Enter")
                except Exception:
                    await page.goto(search_url, wait_until="domcontentloaded", timeout=60000)

                print(f"[{self.store_name}] ⏳ Sayfanın tam yüklenmesi bekleniyor...")
                try:
                    await page.wait_for_selector("article[data-test='mms-product-card'], h1", timeout=8000)
                except Exception:
                    pass

                current_url = page.url
                toxic_price_words = ["taksit", "destek", "puan", "club", "kazan", "indirim"]

                # =====================================================================
                # 🔥 MOD 1: DİREKT ÜRÜN SAYFASI (PDP) YÖNLENDİRMESİ
                # =====================================================================
                if "/product/" in current_url and "search" not in current_url:
                    print(f"[{self.store_name}] 🎯 NOKTA ATIŞI! MediaMarkt bizi direkt Ana Ürün sayfasına yönlendirdi.")
                    
                    rendered_html = await page.content()
                    soup = BeautifulSoup(rendered_html, "lxml")
                    await browser.close()
                    
                    name_tag = soup.select_one("h1")
                    product_name = name_tag.text.strip() if name_tag else query.title()
                    
                    clean_price_val = 0.0
                    possible_prices = []
                    
                    main_area = soup.select_one("div[data-test='rms-pdp-offer-selection'], div[class*='pdp-offer']") or soup
                    price_nodes = main_area.select("[data-test='branded-price-whole-value'], [data-test='mms-product-price']")
                    
                    for node in price_nodes:
                        for text_chunk in node.stripped_strings:
                            chunk = text_chunk.lower()
                            if any(x in chunk for x in toxic_price_words): continue
                                
                            if "₺" in chunk or "tl" in chunk or ",-" in chunk:
                                safe_text = chunk.replace(",-", ",00").replace("₺", "")
                                temp_price = self.clean_price(safe_text)
                                if temp_price > 10:
                                    possible_prices.append(temp_price)
                                
                    if possible_prices:
                        clean_price_val = min(possible_prices)
                        
                    if clean_price_val > 10:
                        products.append(Product(
                            product_name=product_name, price=clean_price_val, currency="TRY",
                            store_name=self.store_name, direct_url=current_url, in_stock=True
                        ))
                        print(f"[{self.store_name}] ✅ TEKİL ÜRÜN EKLENDİ: {product_name[:40]}... | {clean_price_val} TL")
                    else:
                        print(f"[{self.store_name}] ❌ Fiyat okunamadı.")
                        
                    return products

                # =====================================================================
                # 🔥 MOD 2: STANDART LİSTELEME SAYFASI (SRP)
                # =====================================================================
                print(f"[{self.store_name}] 📜 Liste algılandı, derin kaydırma yapılıyor...")
                for _ in range(6):
                    await page.keyboard.press("PageDown")
                    await page.wait_for_timeout(1000)

                rendered_html = await page.content()
                await browser.close()

            soup = BeautifulSoup(rendered_html, "lxml")
            product_cards = soup.select("article[data-test='mms-product-card'], div[data-test*='product-card'], div[class*='product-wrapper'], .product-item")

            if not product_cards:
                print(f"[{self.store_name}] ❌ Hiçbir ürün kartı yakalanamadı.")
                return products

            print(f"[{self.store_name}] 🔍 İncelenen kart sayısı: {len(product_cards)}")

            # BaseScraper'dan gelen gücü kullanıyoruz!
            query_words = self.normalize_text(query).split()
            blacklist_accessories = ["kılıf", "kılıfı", "koruyucu", "cam", "kablo", "kablosu", "şarj", "sarj", "adaptör", "adaptörü", "kordon", "kayış"]
            is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

            for card in product_cards:
                try:
                    link_tag = card.select_one("a[data-test='mms-router-link'], a[href*='/product/'], a[href*='.html']") or card.select_one("a")
                    if not link_tag or not link_tag.get("href"):
                        continue
                    
                    raw_url = link_tag.get("href", "")
                    if any(x in raw_url.lower() for x in ["/search", "javascript:", "sepet"]):
                        continue
                        
                    direct_url = self.clean_url(raw_url)
                    if not direct_url.startswith("http"):
                        direct_url = f"{self.base_url}{direct_url}" if direct_url.startswith("/") else f"{self.base_url}/{direct_url}"

                    name_tag = (
                        card.select_one("p[data-test*='product-title']")
                        or card.select_one("h2")
                        or card.select_one("h3")
                        or card.select_one("a[data-test*='title']")
                        or link_tag
                    )
                    
                    product_name = name_tag.text.strip() if name_tag else ""
                    if not product_name or len(product_name) < 5:
                        img_tag = card.select_one("img[alt]")
                        if img_tag: product_name = img_tag.get("alt", "").strip()

                    if not product_name or len(product_name) < 5:
                        continue

                    # 🔥 YENİ NESİL KESKİN NİŞANCI FİLTRESİ
                    # --- Ürün adını bulduğumuz yerin hemen altı ---

                    # 1. Keskin Nişancı Filtresi (Kelime Eşleşmesi)
                    normalized_title = self.normalize_text(product_name)
                    if not all(word in normalized_title for word in query_words):
                        continue # Aranan kelimelerin hepsi başlıkta yoksa çöpe at!

                    # 2. Aksesuar Kalkanı
                    product_name_lower = product_name.lower()
                    if not is_accessory_search and any(bad_word in product_name_lower for bad_word in blacklist_accessories):
                        continue # Telefon ararken kılıf/kablo bulursa çöpe at!

                    toxic_elements = card.select("del, [data-test*='strike-price'], [class*='strike'], [class*='old-price']")
                    for toxic in toxic_elements:
                        toxic.decompose()

                    clean_price_val = 0.0
                    possible_prices = []
                    
                    price_nodes = card.select("[data-test*='price'], [data-test='branded-price-whole-value']")
                    for node in price_nodes:
                        for text_chunk in node.stripped_strings:
                            chunk = text_chunk.lower()
                            
                            if any(x in chunk for x in toxic_price_words): 
                                continue
                                
                            if "₺" in chunk or "tl" in chunk or ",-" in chunk:
                                safe_text = chunk.replace(",-", ",00").replace("₺", "")
                                temp_price = self.clean_price(safe_text)
                                if temp_price > 10:
                                    possible_prices.append(temp_price)
                    
                    if possible_prices:
                        clean_price_val = min(possible_prices)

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
                    
                    print(f"[{self.store_name}] ✅ EKLENDİ: {product_name[:35]}... | {clean_price_val} TL")

                except Exception:
                    continue

        except Exception as e:
            print(f"[{self.store_name}] ❌ Hata: {str(e)}")

        return products


if __name__ == "__main__":
    async def test_run():
        scraper = MediaMarktScraper()
        results = await scraper.search_products("çamaşır makinası")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())