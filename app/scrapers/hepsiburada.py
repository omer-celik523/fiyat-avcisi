import asyncio
import urllib.parse
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from app.models.product import Product
from app.scrapers.base_scraper import BaseScraper


class HepsiburadaScraper(BaseScraper):
    def __init__(self):
        super().__init__(
            store_name="Hepsiburada",
            base_url="https://www.hepsiburada.com",
        )

    async def search_products(self, query: str) -> List[Product]:
        products = []
        formatted_query = urllib.parse.quote_plus(query.strip())
        search_url = f"{self.base_url}/ara?q={formatted_query}"

        print(f"[{self.store_name}] 🛡️ Direkt Işınlanma Motoru ve Röntgen Raporu Devrede...")

        query_words = self.normalize_text(query).split()
        blacklist_accessories = ["kılıf", "kılıfı", "koruyucu cam", "kablo", "kablosu", "şarj adaptörü", "şarj aleti", "kordon", "kayış", "bakım paketi", "yedek parça"]
        is_accessory_search = any(acc in query.lower() for acc in blacklist_accessories)

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True, # 🔥 SİSTEM ARKA PLANA ALINDI
                    channel="chrome", # 🔥 MUCİZE BURADA: Playwright'ın sahte tarayıcısını değil, bilgisayarındaki orijinal Google Chrome'u kullanır!
                    args=[
                        "--disable-blink-features=AutomationControlled", 
                        "--no-sandbox",
                        "--disable-infobars",
                        "--window-size=1920,1080",
                    ],
                )
                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                    viewport={"width": 1920, "height": 1080},
                    locale="tr-TR",
                    timezone_id="Europe/Istanbul"
                )
                page = await context.new_page()

                # 🔥 GELİŞMİŞ DATADOME KANDIRMA SCRİPTİ
                await page.add_init_script("""
                    // 1. Webdriver izini sil
                    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                    
                    // 2. Orijinal Chrome objesini taklit et
                    window.chrome = { runtime: {} };
                    
                    // 3. Arka planda olsa bile sahte tarayıcı eklentileri (Plugin) varmış gibi göster
                    Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
                    
                    // 4. Dil ayarlarını insan gibi göster
                    Object.defineProperty(navigator, 'languages', { get: () => ['tr-TR', 'tr', 'en-US', 'en'] });
                """)

                print(f"[{self.store_name}] 🏠 Çerezler için ana sayfaya uğranıyor...")
                await page.goto(self.base_url, wait_until="domcontentloaded", timeout=60000)
                await page.wait_for_timeout(1500)

                try:
                    cookie_btn = page.locator("button:has-text('Kabul Et'), #onetrust-accept-btn-handler").first
                    if await cookie_btn.is_visible(timeout=2000):
                        await cookie_btn.click(force=True)
                except Exception:
                    pass

                # 🔥 BÜYÜK DEĞİŞİM: Arama kutusuyla uğraşmadan direkt linke ışınlanıyoruz!
                print(f"[{self.store_name}] 🚀 Doğrudan arama sayfasına ışınlanıyor: {search_url}")
                await page.goto(search_url, wait_until="domcontentloaded", timeout=60000)

                print(f"[{self.store_name}] ⏳ Ürünlerin listeye dökülmesi bekleniyor...")
                try:
                    await page.wait_for_selector("a[href*='-p-HB']", timeout=10000)
                except Exception:
                    print(f"[{self.store_name}] ⚠️ Ürün linkleri anında yüklenmedi, kaydırmaya geçiliyor.")

                current_url = page.url

                # =====================================================================
                # 🔥 MOD 1: DİREKT ÜRÜN SAYFASI (PDP) YÖNLENDİRMESİ
                # =====================================================================
                if "-p-hb" in current_url.lower() and "ara?q=" not in current_url.lower():
                    print(f"[{self.store_name}] 🎯 NOKTA ATIŞI! Yönlendirme algılandı.")
                    
                    rendered_html = await page.content()
                    soup = BeautifulSoup(rendered_html, "lxml")
                    await browser.close()
                    
                    name_tag = soup.select_one("h1")
                    product_name = name_tag.text.strip() if name_tag else query.title()
                    
                    clean_price_val = 0.0
                    possible_prices = []
                    price_nodes = soup.select("[data-test-id='default-price'], [data-test-id='price']")
                    
                    for node in price_nodes:
                        # Fiyatın ve TL'nin farklı span'larda olma ihtimaline karşı birleştirme
                        full_text = " ".join(node.stripped_strings).lower()
                        if "₺" in full_text or "tl" in full_text:
                            safe_text = full_text.replace("tl", "").replace("₺", "").strip()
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
                        
                    return products

                # =====================================================================
                # 🔥 MOD 2: STANDART LİSTELEME SAYFASI (SRP)
                # =====================================================================
                print(f"[{self.store_name}] 📜 Liste algılandı, derin kaydırma yapılıyor...")
                for _ in range(8):
                    await page.keyboard.press("PageDown")
                    await page.wait_for_timeout(1000)

                rendered_html = await page.content()
                await browser.close()

            print(f"[{self.store_name}] 🛠️ HTML ayrıştırılıyor...")
            soup = BeautifulSoup(rendered_html, "lxml")

            product_cards = soup.select("li[class*='productListContent'], article[class*='productCard']")
            
            if not product_cards:
                all_links = soup.select("a[href*='-p-HB']")
                for a in all_links:
                    parent = a.find_parent("li") or a.find_parent("div", attrs={"data-test-id": "product-card-container"})
                    if not parent:
                        parent = a.parent.parent if a.parent else a
                    if parent and parent not in product_cards:
                        product_cards.append(parent)

            if not product_cards:
                print(f"[{self.store_name}] ❌ Hiçbir ürün kartı yakalanamadı.")
                return products

            print(f"[{self.store_name}] 🔍 Yakalanan ürün kartı sayısı: {len(product_cards)}")

            # 🔥 OTOPSİ SAYAÇLARI
            skipped_word = 0
            skipped_acc = 0
            skipped_price = 0

            for card in product_cards[:30]:
                try:
                    link_tag = card.select_one("a[href*='-p-HB'], a[href*='-p-']")
                    if not link_tag: 
                        continue

                    raw_url = link_tag.get("href", "")
                    if "kampanya" in raw_url.lower(): continue

                    direct_url = self.clean_url(raw_url)
                    if not direct_url.startswith("http"):
                        direct_url = f"{self.base_url}{direct_url}" if direct_url.startswith("/") else f"{self.base_url}/{direct_url}"

                    product_name = link_tag.get("title", "").strip()
                    if not product_name or len(product_name) < 5:
                        name_tag = card.select_one("h3")
                        product_name = name_tag.text.strip() if name_tag else ""

                    if not product_name or len(product_name) < 5:
                        continue

                    # KELİME FİLTRESİ
                    normalized_title = self.normalize_text(product_name)
                    if not all(word in normalized_title for word in query_words):
                        skipped_word += 1
                        continue

                    # AKSESUAR FİLTRESİ
                    product_name_lower = product_name.lower()
                    if not is_accessory_search and any(bad_word in product_name_lower for bad_word in blacklist_accessories):
                        skipped_acc += 1
                        continue

                    # FİYAT FİLTRESİ
                    toxic_elements = card.select("del, [data-test-id='price-old-price'], [class*='oldPrice']")
                    for toxic in toxic_elements:
                        toxic.decompose()

                    clean_price_val = 0.0
                    possible_prices = []
                    
                    price_nodes = card.select("[data-test-id^='final-price'], [class*='finalPrice']")
                    if not price_nodes:
                        price_nodes = card.select("[data-test-id='price-current-price'], div[class*='price']")

                    for node in price_nodes:
                        # 🔥 Fiyatı tek bir bütün olarak oku (Ayrık yazılmış TL'leri kaçırmamak için)
                        full_text = " ".join(node.stripped_strings).lower()
                        
                        if "premium" in full_text or "taksit" in full_text or "ayda" in full_text or "peşin" in full_text:
                            continue
                            
                        if "tl" in full_text or "₺" in full_text:
                            safe_text = full_text.replace("tl", "").replace("₺", "").strip()
                            temp_price = self.clean_price(safe_text)
                            if temp_price > 10:
                                possible_prices.append(temp_price)
                    
                    if possible_prices:
                        clean_price_val = min(possible_prices)

                    if clean_price_val < 10 or any(p.direct_url == direct_url for p in products):
                        skipped_price += 1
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

            # 🔥 OTOPSİ RAPORUNU EKRANA YAZDIR
            print(f"\n[{self.store_name}] 📊 OTOPSİ RAPORU:")
            print(f"  🟢 Başarıyla Eklendi: {len(products)}")
            print(f"  🔴 Atlandı (Kelime Uyuşmazlığı): {skipped_word}")
            print(f"  🔴 Atlandı (Aksesuar Kalkanı): {skipped_acc}")
            print(f"  🔴 Atlandı (Fiyat Bulunamadı): {skipped_price}\n")

        except Exception as e:
            print(f"[{self.store_name}] ❌ Hata: {str(e)}")

        return products

if __name__ == "__main__":
    async def test_run():
        scraper = HepsiburadaScraper()
        results = await scraper.search_products("elektrikli süpürge")
        print(f"\n✅ {scraper.store_name}: Toplam {len(results)} ürün çekildi!\n" + "="*50)
        for p in results[:5]:
            print(f"📦 {p.product_name}\n💰 {p.price:,.2f} {p.currency} | 🔗 {p.direct_url}\n" + "-"*30)
    asyncio.run(test_run())