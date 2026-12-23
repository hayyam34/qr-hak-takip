# QR Hak Takip

Esnaf ve müşteriler için **ters yönlü karekod (reverse QR)** hak tanımlama, düşüm, iade ve denetim logu sistemi.

## Mimari

```text
[GitHub Pages SPA (hayyam34)]  ──HTTPS──┐
                                        ▼
[Flutter Android App] ──────────HTTPS──► [Cloudflare Tunnel (cloudflared)]
                                                │ (yalnızca iç Docker ağı)
                                                ▼
                                         [FastAPI REST API :8000]
                                                │ (yalnızca iç Docker ağı)
                                                ▼
                                         [PostgreSQL 17 Alpine]
```

- **`docker-compose.yml`**: `db` (`postgres:17-alpine`), `api` (FastAPI + SQLAlchemy 2.0 + Alembic), `cloudflared` (opsiyonel `tunnel` profili). Veritabanı ve API dış dünyaya port açmaz.
- **`backend/`**: FastAPI REST API, PostgreSQL 17 şeması ([001_initial_schema.sql](backend/sql/001_initial_schema.sql)), Alembic migrasyonu, HMAC-SHA256 imzalı tek kullanımlık QR intent'leri, `SELECT ... FOR UPDATE` + `idempotency_key` atomik işlemleri, değişmez (`append-only`) `ledger_entries` tablosu.
- **`mobile/`**: Flutter Android uygulaması (açık/koyu/sistem tema, e-posta OTP doğrulama, kamera QR okuyucu, ters yönlü QR üretici, rol/cihaz yetki yönetimi, yerel ses dosyaları + Türkçe kadın sesi `flutter_tts` fallback).
- **`web/`**: GitHub Pages uyumlu statik Vite + React + TypeScript SPA (`base: './'`). İçinde hiçbir gizli anahtar veya veritabanı parolası bulunmaz.
- **`.github/workflows/deploy-pages.yml`**: Onayınızdan sonra `hayyam34` deposunda GitHub Pages yayını için hazır GitHub Actions iş akışı.

## 1. Yerel Kurulum ve Çalıştırma (Onay Sonrası)

1. `.env.example` dosyasını `.env` olarak kopyalayıp güçlü parolalar/secret'lar girin:
   ```powershell
   Copy-Item .env.example .env
   ```
   Önerilen secret üretimi:
   ```powershell
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
2. Docker Desktop açıkken yalnızca iç ağda başlatın (port açılmaz):
   ```powershell
   docker compose up -d --build
   ```
3. Cloudflare Tunnel token'ı `.env` içine eklendikten sonra HTTPS tünelini açın:
   ```powershell
   docker compose --profile tunnel up -d
   ```
   Cloudflare Zero Trust dashboard'da Public Hostname hedefini `http://api:8000` olarak ayarlayın.

## 2. GitHub Pages Yayınlama Adımları (`hayyam34`)

> Onayınız olmadan repo oluşturulmamış ve push yapılmamıştır.

1. `hayyam34` hesabında yeni bir repo oluşturun (örn. `qr-hak-takip`).
2. GitHub → Repo Settings → **Pages** → Source: **GitHub Actions**.
3. İsteğe bağlı olarak Repo Settings → Secrets and variables → Actions → **Variables** altına `PUBLIC_API_BASE_URL` = `https://api.yourdomain.com` ekleyin (gizli değildir; yoksa kullanıcı arayüzdeki **API Ayarları** bölümünden girer).
4. Bu klasörü `main` dalına push ettiğinizde `.github/workflows/deploy-pages.yml` otomatik derleyip yayınlayacaktır.

## 3. Veritabanı Yedekleme ve Geri Yükleme (`pg_dump`)

PowerShell:
```powershell
.\scripts\backup_db.ps1            # Sıkıştırılmış custom format (.dump)
.\scripts\backup_db.ps1 -PlainSql  # Düz SQL (.sql)
```

Bash / Linux:
```bash
./scripts/backup_db.sh
./scripts/backup_db.sh --sql
```

Geri yükleme (custom format):
```bash
docker compose exec -T db pg_restore -U qr_app -d qr_hak_takip --clean --if-exists < backups/DOSYA.dump
```

## 4. Türkçe Kadın Sesi Dosyaları

Yerel sesler `mobile/assets/audio/` ve `web/public/audio/` içinde tutulur. Varsayılan olarak offline-güvenli WAV yer tutucu tonlar üretilmiştir. Doğal Türkçe kadın sesi (`tr-TR-EmelNeural`) MP3 dosyalarını üretmek için:
```powershell
pip install edge-tts
python scripts/generate_audio_assets.py
```
Ses dosyası çalınamadığında Android tarafında `flutter_tts`, web tarafında `speechSynthesis` (`tr-TR`) otomatik devreye girer.

## 5. Onay Bekleyen Dış Hesap / Güvenlik Adımları

- [ ] `hayyam34` GitHub hesabında yeni repo adı, oluşturma, push ve GitHub Pages açma onayı
- [ ] Cloudflare Tunnel token ve public API alan adı (DNS kaydı)
- [ ] Üretim DB parolası, `JWT_SECRET`, `QR_SIGNING_SECRET` ve e-posta doğrulama için SMTP bilgileri (veya ilk etapta `SMTP_MODE=console` ile kalma tercihi)
- [ ] Docker Desktop başlatma ve `docker compose up` çalıştırma onayı (isteğe bağlı olarak yalnızca `127.0.0.1:8000` debug portu gerekip gerekmediği)
