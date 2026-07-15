from typing import Optional
from pydantic import BaseModel, Field

class Product(BaseModel):
    product_name: str = Field(..., description="Ürünün tam adı")
    price: float = Field(..., description="Güncel fiyat (TL cinsinden saf sayı)")
    currency: str = Field(default="TRY", description="Para birimi")
    store_name: str = Field(..., description="Mağaza adı (Örn: Vatan, Akakçe)")
    direct_url: str = Field(..., description="Yönlendirmesiz doğrudan ürün detay linki")
    in_stock: bool = Field(default=True, description="Stok durumu")
    image_url: Optional[str] = Field(default=None, description="Ürün görsel linki (Opsiyonel)")