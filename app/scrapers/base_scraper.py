import re
import urllib.parse
from typing import List
from bs4 import Tag

from app.models.product import Product


class BaseScraper:
    def __init__(self, store_name: str, base_url: str):
        self.store_name = store_name
        self.base_url = base_url

    def clean_url(self, raw_url: str) -> str:
        if not raw_url:
            return ""
        
        # Linkin başındaki ve sonundaki boşlukları temizle
        raw_url = raw_url.strip()
        
        if raw_url.startswith("//"):
            return f"https:{raw_url}"
            
        if raw_url.startswith("/"):
            # 🔥 MUCİZE DÜZELTME: Başı kesik (göreceli) linkleri otomatik olarak mağazanın ana adresiyle birleştir!
            # rstrip("/") kullanarak "site.com/" ile "/urun" birleştiğinde "site.com//urun" olmasını engelliyoruz.
            base = self.base_url.rstrip("/") 
            return f"{base}{raw_url}"
            
        return raw_url
    
    def normalize_text(self, text: str) -> str:
        """Türkçe karakterleri ve yaygın yazım hatalarını standartlaştırır."""
        if not text:
            return ""
            
        t = text.lower().strip()
        
        # Sık yapılan harf ve kelime hataları sözlüğü
        rep = {
            "ı": "i", "ş": "s", "ç": "c", "ö": "o", "ğ": "g", "ü": "u",
            "makinası": "makinesi", 
            "makinasi": "makinesi", 
            "makina": "makine",
            "bilgisayarı": "bilgisayar",
            "bilgisayari": "bilgisayar",
            "klavyesi": "klavye",
            "faresi": "fare",
            "mouseu": "mouse"
        }
        
        for k, v in rep.items():
            t = t.replace(k, v)
            
        return t

    def clean_price(self, text: str) -> float:
        if not text:
            return 0.0
            
        text = str(text).lower().replace("tl", "").replace("₺", "").replace("try", "").strip()
        
        if not any(char.isdigit() for char in text):
            return 0.0
            
        # Sadece rakam, virgül ve noktayı bırak
        cleaned_text = re.sub(r'[^\d.,]', '', text)
        
        if not cleaned_text:
            return 0.0

        # Eğer hem virgül hem nokta varsa
        if '.' in cleaned_text and ',' in cleaned_text:
            if cleaned_text.rfind(',') > cleaned_text.rfind('.'):
                # Virgül ondalık ayırıcı (Türkiye formatı)
                cleaned_text = cleaned_text.replace('.', '').replace(',', '.')
            else:
                # Nokta ondalık ayırıcı (US formatı)
                cleaned_text = cleaned_text.replace(',', '')
        elif ',' in cleaned_text:
            # Sadece virgül var
            if len(cleaned_text.split(',')[-1]) == 3:
                # Büyük ihtimalle binlik ayırıcı: 1,000
                cleaned_text = cleaned_text.replace(',', '')
            else:
                # Ondalık ayırıcı: 100,50
                cleaned_text = cleaned_text.replace(',', '.')
        elif '.' in cleaned_text:
            # Sadece nokta var
            if len(cleaned_text.split('.')[-1]) == 3:
                # Binlik ayırıcı: 1.000
                cleaned_text = cleaned_text.replace('.', '')
        
        try:
            return float(cleaned_text)
        except ValueError:
            return 0.0

    def extract_smart_price(self, card: Tag) -> float:
        # 2. 10 MAĞAZA İÇİN NİHAİ KESKİN NİŞANCI SEÇİCİLERİ
        priority_selectors = [
            # 🔥 D&R SEPET/KAMPANYA FİYATI (Ömer'in Keşfi - İlk Bunu Arayacak)
            ".campaign-price span", ".campaign-price", "[class*='campaign-price']",
                
            ".sale-price", "[data-testid='sale-price']", ".discounted-price", # Trendyol
            ".current-price_current", ".sanitized-current-price", ".basket-price-original-wrapper", 
            ".current-price_price-wrapper", ".prc-box-dscntd", ".prc-box-sllng", 
                
            ".price-currency", "ins[itemprop='price']", ".newPrice ins", "ins", ".newPrice", # n11
            "[data-test='mms-product-price']", "[data-test*='branded-price']",  # MediaMarkt
            "[data-test='mms-price']", "[data-test='cofr-price product-price']", "[data-test*='price']", 
            "[data-cs-pb-price-text]", ".price--discounted", ".product__price--new", # ÇiçekSepeti
            "[itemprop='price']", "span[itemprop='price']", # İncehesap
            ".sgm-discount-price", ".sgm-price",        # İtopya
            "[class*='plpSpecialPriceValue']", "[class*='specialPriceValue']", # PttAVM
            ".prc.prc-third",                           # Teknosa
            ".cash-price", ".m-price", ".price-discount", ".a-price-cash", # Turkcell
        
            # D&R'ın Normal Fiyatları (Kampanya yoksa bunlara düşecek)
            ".new-price", ".prd-price", ".price",       
                
            ".a-price .a-offscreen", ".a-price-whole",  # Amazon
            ".product-list__price",                     # Vatan
            "[class*='price' i]", "[class*='fiyat' i]"  # Genel Yakalayıcı
        ]

        for selector in priority_selectors:
            elements = card.select(selector)
            for el in elements:
                # 🔥 MUCİZE DÜZELTME: Sınıf isimlerini metne çevirip alt-metin (substring) araması yapıyoruz!
                # Böylece "campaign-price-old" class'ının içindeki "old" kelimesi de yakalanacak.
                class_list = el.get("class", [])
                class_str = " ".join(class_list).lower()
                
                if el.find_parent("del") or "old" in class_str or "strike" in class_str:
                    continue
                
                price = self.clean_price(el.text)
                if price > 10.0:
                    return price

        # Fallback: Tag içindeki metinleri RegEx ile tara
        texts = list(card.stripped_strings)
        for text in texts:
            if re.search(r'\d+[\.,]\d+', text) or "TL" in text.upper() or "₺" in text:
                price = self.clean_price(text)
                if price > 10.0:
                    return price

        return 0.0

    async def search_products(self, query: str) -> List[Product]:
        raise NotImplementedError("This method must be implemented by subclasses.")