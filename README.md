# LAB2 - Sınav Planlama Sistemi (Düzenli Sürüm)

## Kurulum
```bash
pip install -r requirements.txt
$env:DATABASE_URL="mysql+pymysql://user:pass@localhost:3306/lab3proje"
python -m backend.seed
python run.py
```

## Mantık Düzeltmeleri
- Giriş yapılmadan **PDF/Excel export linkleri görünmez**
- Export endpointleri **login_required** + rol kontrolü (admin/dept)
- Login sonrası **role'e göre doğru panel**e yönlendirme
- RBAC: 401/403 sayfaları ile net hata yönetimi

## Roller
- Admin: admin@uni.com / 1234
- Bölüm Yetkilisi: dept@uni.com / 1234
- Hoca: selim.yildiz@uni.com / 1234
- Öğrenci: seed sonrası oluşan ogr...@uni.com / 1234

## Notlar (Guncel)
- MySQL icin `DATABASE_URL` ayarlayin (alternatif: `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DB`).
- MySQL'de veritabani once olusturulmus olmali (ornek: `CREATE DATABASE lab3proje CHARACTER SET utf8mb4`).
- Excel cikti icin `openpyxl` gereklidir (requirements.txt).
- Ogrenci listesi ice aktarma: Bolum panelindeki "Ogrenci Listesi Iceri Aktar" bolumunu kullanin.
