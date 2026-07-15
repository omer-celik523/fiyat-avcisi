# 1. Hafif ve modern bir Python sürümü kullan
FROM python:3.11-slim

# 2. Linux işletim sistemi için gerekli temel araçları yükle
RUN apt-get update && apt-get install -y \
    wget \
    gnupg \
    && rm -rf /var/lib/apt/lists/*

# 3. Çalışma dizinini ayarla
WORKDIR /project

# 4. Kütüphane listesini kopyala ve yükle
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 5. Playwright ve Chromium tarayıcı bağımlılıklarını kur! (En kritik aşama)
RUN playwright install --with-deps chromium

# 6. Projenin geri kalan tüm dosyalarını içeri kopyala
COPY . .

# 7. Dışarıya 8000 portunu aç
EXPOSE 8000

# 8. Kapsül çalıştığında FastAPI sunucusunu ayağa kaldır
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]