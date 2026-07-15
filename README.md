# 🚀 Fiyat Avcısı | Gelişmiş Asenkron Karşılaştırma Motoru

**Fiyat Avcısı**, 19 farklı e-ticaret platformunu asenkron olarak tarayan, akıllı önbellekleme (caching) mimarisine sahip ve modern bir web arayüzü sunan yüksek performanslı bir backend projesidir. Geleneksel web kazıma (scraping) yöntemlerinin ötesine geçerek, bot korumalarını aşan tam donanımlı bir sistem mimarisi sunar.

![FastAPI](https://img.shields.io/badge/FastAPI-005571?style=for-the-badge&logo=fastapi)
![Playwright](https://img.shields.io/badge/Playwright-2EAD33?style=for-the-badge&logo=playwright&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-D71F00?style=for-the-badge&logo=sqlite&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)

## 🏗️ Sistem Mimarisi ve Özellikler

- **⚡ Asenkron Scraper Ordusu:** `asyncio` ve `Playwright` kullanılarak aynı anda 19 farklı hedefe istek atılır. Bekleme süreleri minimize edilmiştir.
- **🧠 Akıllı SQL Önbellekleme (Cache):** `SQLAlchemy` ile entegre SQLite veritabanı. Aramalar 12 saat boyunca önbellekte tutulur, veri taze ise botlar çalıştırılmaz ve sonuçlar milisaniyeler içinde sunulur.
- **🔄 Hibrit Arama Kontrolü:** Önbellekteki veriyi atlayıp tüm interneti anlık olarak sıfırdan taramaya zorlayan "Canlı Tarama" (Force Live) bypass parametresi.
- **🛡️ Merkezi Gümrük Kapısı:** Aranan ana kelimenin kökünü analiz edip, aksesuar (kılıf, kablo vb.) gibi alakasız ürünleri filtreleyen özel normalizasyon algoritması.
- **🐳 Container Mimarisi:** Tüm proje, tarayıcı bağımlılıklarıyla birlikte tek bir `Dockerfile` içinde izole edilmiş ve canlıya alınmaya (deployment) hazır hale getirilmiştir.
- **🎨 Premium UI:** TailwindCSS ile hazırlanmış, asenkron `fetch` API ile haberleşen, gece mavisi tonlarında sekme (tab) tabanlı modern arayüz.

## 🛠️ Kullanılan Teknolojiler

- **Backend:** Python 3.11, FastAPI, Uvicorn, asyncio
- **Veri Kazıma & İşleme:** Playwright, BeautifulSoup4, lxml
- **Veritabanı:** SQLAlchemy (ORM), SQLite
- **Frontend:** HTML5, TailwindCSS, Jinja2 Templates
- **DevOps:** Docker

## 💻 Kurulum ve Çalıştırma

Projeyi kendi bilgisayarınızda çalıştırmak için aşağıdaki adımları izleyebilirsiniz.

### 1. Seçenek: Docker ile Çalıştırma (Önerilen)
Sisteminizde hiçbir kütüphane veya tarayıcı kurmanıza gerek kalmadan projeyi tek komutla ayağa kaldırın:
```bash
# Repoyu klonlayın
git clone [https://github.com/omer-celik523/fiyat-karsilastirma-engine.git](https://github.com/omer-celik523/fiyat-karsilastirma-engine.git)
cd fiyat-karsilastirma-engine

# Docker imajını oluşturun
docker build -t fiyat-avcisi .

# Konteyneri başlatın
docker run -p 8000:8000 fiyat-avcisi