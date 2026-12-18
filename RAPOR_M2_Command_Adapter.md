@'
# HelpDesk Sistemi – Güncel Özellikler ve Tasarım Kalıpları

Mevcut HelpDesk Bilet Yönetim Sistemi'ni geliştirmek için iki yeni özellik üzerinde çalışılmaktadır (`feature/gui` dalı). Bu geliştirmeler yapılırken sistemin mevcut yapısı, SQLite tabanlı veri katmanı ve iş kuralları korunmaktadır. Yeni özelliklerde iki GoF tasarım kalıbı kullanılmaktadır: **Command (Davranışsal)** ve **Adapter (Yapısal)**.

## 1. Bilet İşlem Geçmişi (Ticket Action History) – Command Pattern

**Planlanan Özellik ve Durum:**

Kullanıcıların biletler üzerinde yaptığı işlemleri takip edebileceği bir geçmiş sistemi planlanmaktadır. Bilet oluşturma, personele atama, çözme, kapatma ve yeniden açma gibi işlemler ayrı komut nesneleri olarak tasarlanacaktır.

Bunun için `Command(ABC)` adında soyut bir arayüz oluşturulacak. `CreateTicketCommand`, `AssignTicketCommand`, `ResolveTicketCommand` ve `CloseTicketCommand` gibi sınıflar bu arayüzü uygulayacaktır. Ayrıca `CommandInvoker` sınıfı komutları çalıştıracak ve başarılı işlemleri `CommandRecord` olarak kaydedecektir. Kullanıcılar CLI menüsüne eklenecek **History** seçeneği (ve ilgili GUI entegrasyonu) üzerinden işlem geçmişini görüntüleyebilecektir.

**Neden Command?**

Şu anda CLI üzerinden bilet işlemleri doğrudan `TicketService` ve `AssignmentService` metotları çağrılarak gerçekleştirilmektedir. Bu yapıda her işlemin geçmişini ayrı ayrı takip etmek zorlaşabilir. Command kalıbını kullanarak her işlemi bağımsız bir nesne hâline getirmek ve bütün işlemleri tek bir mekanizma üzerinden yönetmek hedeflenmektedir.

Ayrıca mevcut State kalıbının kurallarını korumak için rastgele bir `undo()` özelliği eklenmemektedir. Bunun yerine, kurallara uygun yeniden açma işlemi `ReopenTicketCommand` ile gerçekleştirilecektir.

## 2. Çoklu Bildirim Sağlayıcıları (Multiple Notification Providers) – Adapter Pattern

**Uygulama Durumu ve Planlanan Adımlar:**

HelpDesk sisteminin farklı bildirim sağlayıcılarıyla çalışabilmesi için Adapter katmanı geliştirilmektedir. `src/helpdesk/patterns/adapter/providers.py` dosyasında simüle edilmiş `LegacySMSClient` (`dispatch_sms`) ve `ExternalEmailClient` (`deliver_mail`) sınıfları oluşturulmuş ve `tests/test_adapter.py` altındaki 25 test `pytest` ile doğrulanmıştır.

Mevcut `NotificationService` arayüzü korunarak `SMSAdapter` ve `EmailAdapter` sınıfları eklenecek; böylece SMS ve e-posta sağlayıcılarının beklediği farklı parametreler ve dönüş değerleri (örneğin `msg-XXXX` kimliği) uyumlu formata dönüştürülecektir. CLI menüsüne **Notifications** seçeneğinin eklenmesi planlanmaktadır.

**Neden Adapter?**

Her bildirim sağlayıcısı aynı metotları veya parametreleri kullanmayabilir. Bu nedenle sağlayıcıları doğrudan mevcut sisteme bağlamak yerine Adapter kalıbı tercih edilmektedir.

Bu sayede mevcut Observer ve Decorator yapısını değiştirmeden yeni bildirim sağlayıcıları eklenebilecektir. Geliştirme ve test aşamasında gerçek API bağlantıları yerine simüle edilmiş sağlayıcılar kullanılmaktadır.

## 3. Benzer Tasarım Kalıplarından Farkları

- **Command ve Strategy:** Strategy, aynı işlemi gerçekleştirmek için farklı algoritmalar sunar. Örneğin biletleri önceliğe veya son teslim tarihine göre sıralamak için kullanılabilir. Command ise yapılacak işlemi bir nesne olarak temsil eder. Bu projede bilet oluşturma veya çözme işlemleri Command ile yönetilecektir.
- **Adapter ve Decorator:** Decorator, mevcut arayüzü değiştirmeden nesneye yeni özellikler ekler. Adapter ise farklı bir arayüze sahip nesnenin mevcut sistemle uyumlu çalışmasını sağlar.
- **Adapter ve Facade:** Facade, karmaşık bir sistemi daha kolay kullanmak için basit bir arayüz sunar. Adapter'ın amacı ise uyumsuz arayüzleri birbirine uyarlamaktır.

## 4. Beklenen Sonuç ve Doğrulama

Bu iki özelliğin eklenmesiyle kullanıcıların bilet işlemlerini daha kolay takip edebilmesi ve farklı bildirim kanallarının aynı sistem üzerinden kullanılabilmesi hedeflenmektedir. Aşama takibi `Proje_2.stage_report.txt` üzerinden yapılmakta olup `feature/gui` dalındaki Adapter sağlayıcı ve testleri `pytest` ile doğrulanmıştır (25/25 `PASSED`).
'@ | Set-Content -Encoding UTF8 RAPOR_M2_Command_Adapter.md