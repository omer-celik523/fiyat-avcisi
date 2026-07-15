from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from datetime import datetime

# SQLite veritabanı dosyamızın adı
SQLALCHEMY_DATABASE_URL = "sqlite:///./fiyat_avcisi.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

# 1. TABLO: Yapılan Aramaların Kaydı (Örn: "iphone 15")
class SearchCache(Base):
    __tablename__ = "search_cache"

    id = Column(Integer, primary_key=True, index=True)
    query_text = Column(String, unique=True, index=True) # "iphone 15"
    last_updated = Column(DateTime, default=datetime.utcnow) # "En son ne zaman arandı?"
    
    # Bu aramaya bağlı ürünlerle ilişki (One-to-Many)
    products = relationship("Product", back_populates="search", cascade="all, delete")

# 2. TABLO: Bulunan Ürünlerin Kaydı
class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    search_id = Column(Integer, ForeignKey("search_cache.id"))
    store_name = Column(String, index=True)
    product_name = Column(String)
    price = Column(Float)
    currency = Column(String, default="TRY")
    url = Column(String)

    # Bağlı olduğu aramayla ilişki
    search = relationship("SearchCache", back_populates="products")

# Veritabanını ve tabloları yarat
Base.metadata.create_all(bind=engine)