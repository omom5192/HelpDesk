# HelpDesk - proje durumu

Kısa özet: uygulama hazır. Başlangıçta sadece bilet oluşturup listeleyen küçük bir konsol programıydı, sonunda tasarım kalıplarının hepsi birbirine bağlı hale geldi. Aşağıda ne yaptığımızı ve hangi noktaları sonradan düzelttiğimizi yazdım.

## Veritabanı tarafı

SQLite üzerinde dört tablo var: `staff`, `tickets`, `ticket_activity` ve `notifications`. Tüm bilet alanlarını tek bir `tickets` tablosunda tutmayı seçtik; ayrı bilet türleri için ayrı tablo açmak hem sorguları zorlaştıracaktı hem de aynı kayıt kaydetme kodunu üç kez yazmamıza yol açacaktı.

Başta birkaç şeyi atlamıştık, sonradan düzelttik:

- SQLite foreign key'leri varsayılan olarak kapalı tutuyor. Her bağlantıda `PRAGMA foreign_keys = ON` çalıştırıyoruz.
- Tarihleri ISO-8601 metin olarak saklıyoruz. Naive ve aware datetime'ları karşılaştırmak hata verdiği için sıralama stratejisinde `_as_utc()` var.
- Filtrelenen kolonlara indeks ekledik (status, priority, category, staff, deadline, activity.ticket_id).
- Doğrudan oluşturulan bir bilette `updated_at` boş kalabiliyordu; repository artık onu `created_at`'ten dolduruyor.

Şema değişse bile `Database.initialize()` tekrar tekrar çalıştırılabiliyor.

## Kalıplar

- **State:** biletin durum geçişleri (`OPEN`, `IN_PROGRESS`, `RESOLVED`, `CLOSED`) dört ayrı sınıfa bağlandı. Geçersiz geçişler sessizce geçilmiyor, `InvalidTransitionError` atılıyor. 7 günlük yeniden açma kuralı da burada.
- **Factory Method:** her kategori için bir creator var. Zorunlu alanlar (`component` / `affected_account` / `asset_tag` + `location`) ve varsayılan öncelikler bilet oluşturulurken kontrol ediliyor.
- **Strategy:** sıralama için öncelik ve son tarih stratejileri, atama için de en az işi olan personeli seçen strateji var. Ataletsiz çalışma anında değiştirilebiliyor.
- **Observer ve Decorator:** event'ler publisher üzerinden yayınlanıyor; biri konsola yazıyor, diğeri `ticket_activity` tablosuna kayıt atıyor. Bildirime log ve urgent özelliklerini ekleyen decorator'lar ise sadece `main.py`'de birleştiriliyor. Observer sınıflarına dokunmak zorunda kalmadık.
- **Command:** M1:W1 kapsamında `Command` arayüzü, `CommandInvoker` ve değiştirilemez `CommandRecord` geçmiş kayıtları eklendi. Invoker yalnızca `Command` nesnelerini çalıştırıyor ve başarılı komutları UTC zaman damgasıyla kaydediyor. M1:W2 ile altı somut komut (`CreateTicketCommand`, `AssignTicketCommand`, `StartProgressCommand`, `ResolveTicketCommand`, `CloseTicketCommand`, `ReopenTicketCommand`) eklendi. M1:W3 ile CLI `[1]`, `[5]` ve `[7]` işlemleri invoker üzerinden çalışıyor; `[8] History` komut geçmişini ve kalıcı activity kayıtlarını gösteriyor.

## Atama ve BR-7 kuralı

- Atama işlemi `OPEN` ve `IN_PROGRESS` durumundaki biletlerle sınırlandırıldı (`ensure_assignable` ve `assign`).
- `RESOLVED` durumundaki bir bilete atama yapılmaya çalışıldığında `DomainError` ile `Cannot assign a RESOLVED ticket.` mesajı döndürülür.

## Testler

`pytest` ile son durum: **258 geçti, 7 atlandı** (`258 passed, 7 skipped`). Atlananlar bilinçli: durum matrisinde geçişin serbest olduğu hücreler, orada hata mesajı test edilemediği için atlanıyor.

Testler birbirini etkilemesin diye her test kendi geçici veritabanını kullanıyor. Birim testlerinin yanında durum matrisi, sözleşmeler (Command arayüzü ve komut geçmişi dahil), seed, repository ve uçtan uca senaryolar için ayrı dosyalar var. Seed'i iki kez çalıştırınca ikincisinin veri eklemediğini de ayrıca kontrol ettik.

## Şu anki durum

Proje çalışır durumda. Elle denemek için `python -m helpdesk.main` çalıştırmak, sonra menüden 1-7 arasında bir sayı girmek yetiyor.