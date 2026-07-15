import asyncio
import urllib.parse
from datetime import datetime, timedelta
from fastapi import FastAPI, Request, Depends
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

# Yeni kurduğumuz Veritabanı motorunu içeri alıyoruz
from database import SessionLocal, SearchCache, Product as DBProduct

# Tüm kazıyıcı modüller
from app.scrapers.vatan import VatanScraper
from app.scrapers.n11 import N11Scraper
from app.scrapers.akakce import AkakceScraper
from app.scrapers.mediamarkt import MediaMarktScraper
from app.scrapers.trendyol import TrendyolScraper
from app.scrapers.hepsiburada import HepsiburadaScraper
from app.scrapers.teknosa import TeknosaScraper
from app.scrapers.amazon import AmazonScraper
from app.scrapers.incehesap import IncehesapScraper
from app.scrapers.pttavm import PttAvmScraper
from app.scrapers.ciceksepeti import CiceksepetiScraper
from app.scrapers.dr import DrScraper
from app.scrapers.turkcell import TurkcellScraper
from app.scrapers.a101 import A101Scraper
from app.scrapers.itopya import ItopyaScraper
from app.scrapers.sinerji import SinerjiScraper
from app.scrapers.a101_kapida import A101KapidaScraper
from app.scrapers.sok import SokScraper
from app.scrapers.migros import MigrosScraper

app = FastAPI(title="Yenilmez Fiyat Karşılaştırma Motoru")
templates = Jinja2Templates(directory="app/templates")

# Kaç saatte bir yeni veri çekilsin? (Örn: 12 Saat)
CACHE_TTL_HOURS = 8

STORES_CONFIG = {
    "Amazon": (AmazonScraper(), "https://www.amazon.com.tr/s?k="),
    "Trendyol": (TrendyolScraper(), "https://www.trendyol.com/sr?q="),
    "Hepsiburada": (HepsiburadaScraper(), "https://www.hepsiburada.com/ara?ifade="),
    "n11": (N11Scraper(), "https://www.n11.com/arama?q="),
    "Migros Sanal Market": (MigrosScraper(), "https://www.migros.com.tr/arama?q="),
    "A101 Kapıda": (A101KapidaScraper(), "https://www.a101.com.tr/arama/?search_text="),
    "ŞOK Market": (SokScraper(), "https://www.sokmarket.com.tr/arama?q="),
    "A101 Ekstra": (A101Scraper(), "https://www.a101.com.tr/arama/?search_text="),
    "PttAVM": (PttAvmScraper(), "https://www.pttavm.com/arama?q="),
    "ÇiçekSepeti Extra": (CiceksepetiScraper(), "https://www.ciceksepeti.com/arama?query="),
    "Vatan Bilgisayar": (VatanScraper(), "https://www.vatanbilgisayar.com/arama/"),
    "MediaMarkt": (MediaMarktScraper(), "https://www.mediamarkt.com.tr/tr/search.html?query="),
    "Teknosa": (TeknosaScraper(), "https://www.teknosa.com/arama/?s="),
    "İncehesap": (IncehesapScraper(), "https://www.incehesap.com/arama/?q="),
    "D&R": (DrScraper(), "https://www.dr.com.tr/search?q="),
    "Turkcell Pasaj": (TurkcellScraper(), "https://www.turkcell.com.tr/pasaj/arama?q="),
    "İtopya": (ItopyaScraper(), "https://www.itopya.com/Arama?q="),
    "Sinerji Bilgisayar": (SinerjiScraper(), "https://www.sinerji.gen.tr/arama?q="),
    "Akakçe": (AkakceScraper(), "https://www.akakce.com/arama/?q=")
}

# Veritabanı bağlantısını sağlayan yardımcı fonksiyon
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/api/search")
async def global_search(query: str, force_live: bool = False, db: Session = Depends(get_db)):
    clean_query = query.strip().lower()
    
    # -------------------------------------------------------------
    # ADIM 1: SQL VERİTABANI KONTROLÜ
    # -------------------------------------------------------------
    cached_search = db.query(SearchCache).filter(SearchCache.query_text == clean_query).first()
    
    # 🔥 SİHİRLİ DOKUNUŞ: Eğer force_live False ise VE veri varsa VE 12 saatten yeniyse önbelleği kullan!
    if not force_live and cached_search and (datetime.utcnow() - cached_search.last_updated) < timedelta(hours=CACHE_TTL_HOURS):
        print(f"⚡ [CACHE HIT] '{clean_query}' için sonuçlar veritabanından saniyesinde getirildi!")
        
        final_response = {}
        for db_product in cached_search.products:
            store_name = db_product.store_name
            if store_name not in final_response:
                encoded_query = urllib.parse.quote(query.strip())
                final_response[store_name] = {
                    "direct_search_url": f"{STORES_CONFIG[store_name][1]}{encoded_query}",
                    "count": 0,
                    "products": []
                }
            
            final_response[store_name]["products"].append({
                "name": db_product.product_name,
                "price": f"{db_product.price:,.2f}",
                "currency": db_product.currency,
                "url": db_product.url,
                "description": "Veritabanından önbelleklenmiş ürün."
            })
            final_response[store_name]["count"] += 1
            
        return final_response

    # -------------------------------------------------------------
    # ADIM 2: CANLI TARAMA (Eğer veri eskiyse veya force_live True ise)
    # -------------------------------------------------------------
    if force_live:
        print(f"🚀 [ZORUNLU CANLI ÇEKİM] '{clean_query}' için veritabanı atlandı! Botlar uyanıyor...")
    else:
        print(f"🤖 [CANLI ÇEKİM] '{clean_query}' için veritabanında taze veri yok. Botlar uyanıyor...")
        
    sem = asyncio.Semaphore(4)
    
    async def safe_scrape(store_name, scraper_obj):
        async with sem:
            try:
                products = await scraper_obj.search_products(query)
                return store_name, products
            except Exception as e:
                print(f"❌ [{store_name}] Tarama hatası pas geçildi: {e}")
                return store_name, []

    tasks = [safe_scrape(name, config[0]) for name, config in STORES_CONFIG.items()]
    results = await asyncio.gather(*tasks)

    # -------------------------------------------------------------
    # ADIM 3: YENİ VERİLERİ SQL VERİTABANINA KAYDET
    # -------------------------------------------------------------
    if cached_search:
        db.delete(cached_search)
        db.commit()
        
    new_search = SearchCache(query_text=clean_query, last_updated=datetime.utcnow())
    db.add(new_search)
    db.commit()
    db.refresh(new_search)

    final_response = {}
    
    for store_name, products in results:
        if products:
            products.sort(key=lambda p: p.price)
            limited_products = products[:40] # Sayfalamayı temsil eden ilk parti
            
            for p in limited_products:
                db_product = DBProduct(
                    search_id=new_search.id,
                    store_name=store_name,
                    product_name=p.product_name,
                    price=p.price,
                    currency=p.currency,
                    url=p.direct_url
                )
                db.add(db_product)

            encoded_query = urllib.parse.quote(query.strip())
            final_response[store_name] = {
                "direct_search_url": f"{STORES_CONFIG[store_name][1]}{encoded_query}",
                "count": len(limited_products),
                "products": [
                    {
                        "name": p.product_name,
                        "price": f"{p.price:,.2f}",
                        "currency": p.currency,
                        "url": p.direct_url,
                        "description": "Canlı olarak çekilmiş güncel ürün."
                    } for p in limited_products
                ]
            }
            
    db.commit()
    return final_response