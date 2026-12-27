# Emlak Asistanı

https://github.com/user-attachments/assets/634875e3-70b1-4381-bfed-c895e0927e5e

Bir buçuk dakikalık Türkçe tanıtım. **Video sessiz başlar, sesi hoparlör simgesinden aç.** Konuşan ses bilgisayarla üretildi, videodaki firmalar, kişiler ve kayıtlar uydurma. Video açılmazsa [buradan indir](https://github.com/Avdylresuldev/gayrimenkul-ilan-yazari/raw/main/docs/tanitim.mp4).

Emlak ofisi için üç iş yapar: ilanı yazar ve yanlışını yakalar, müşteri mesajını okuyup uygun evi bulur, ofis kurallarıyla ilgili soruyu kaynağıyla cevaplar. **Yanlış yazılan yeri metnin içinde kırmızıyla çizer, doğrusunu tek tuşla yazar.** Fiyat değişince yayındaki ilanın artık yanlış olduğunu da söyler.

*For a real estate office: writes listings and strikes out every wrong claim in red, reads customer messages and matches them to homes, answers office questions with the source shown. Prompts are versioned and measured. Runs on your own computer.*

![İlan sayfası](docs/ilan.png)

## Hemen dene

**Windows, hiçbir şey kurmadan:**

1. [EmlakAsistani.exe dosyasını indir](https://github.com/Avdylresuldev/gayrimenkul-ilan-yazari/releases/latest/download/EmlakAsistani.exe).
2. Çift tıkla. Windows uyarı verirse **Ek bilgi**, sonra **Yine de çalıştır** de. Uyarı, dosyanın ücretli bir imzası olmadığı için çıkar.
3. Siyah pencerede **1** yazıp Enter'a bas. Tarayıcı kendiliğinden açılır.

**Mac ve Linux** (Python 3.11 ya da yenisi gerekir):

```bash
git clone https://github.com/Avdylresuldev/gayrimenkul-ilan-yazari
cd gayrimenkul-ilan-yazari
./baslat.sh --demo
```

Windows'ta kaynak koddan çalıştırmak istersen `baslat.bat` dosyasına çift tıkla.

## İki dakikalık örnek

1. Ana sayfada en üstte **Yayındaki ilan artık yanlış** yazıyor. Ataşehir'deki evin fiyatı 9.800.000'den 9.400.000 TL'ye inmiş, ilanda eski fiyat kalmış.
2. **Kadıköy, 3+1** ilanını aç. İlanda 4+1, 5. kat, olmayan bir havuz ve "son fırsat" yazıyor. Hepsi kırmızıyla çizili.
3. **Düzelebilenlerin hepsini düzelt** düğmesine bas. Oda, kat, metro ve baskı dili düzelir. Havuz kalır: evde var mı yok mu, ona sen karar verirsin.
4. Havuzlu cümleyi alttaki kutudan sil, **Kaydet ve kontrol et** de. Metni oku, kutuyu işaretle, onayla.
5. Onaylanan ilanı kopyala, ilan sitesine yapıştır.
6. **Müşteriler** sayfasında Elif Örnek'in mesajına bak. Anlaşılan yerler sarı, uyan ev altında, cevap hazır. Murat eski fiyatı yazmış, cevapta güncel fiyat var.
7. **Ofise sor** sayfasında "Pazar günü ev gösterebilir miyim?" diye sor. Cevabın geldiği belge altında yazar. Belgede olmayanı sorarsan uydurmaz.

| Müşteri mesajı | Ofise sor |
| --- | --- |
| ![Müşteriler](docs/musteriler.png) | ![Ofise sor](docs/sor.png) |

## Kendi ofisinde kullan

1. Programı aç, **2** yaz. Ofis adını, kullanıcı adını ve parolanı gir.
2. Boş Excel şablonunu indir, evlerini yaz ve dosyayı ana sayfadaki kutuya bırak. Yanlış satır diğerlerini durdurmaz; hangi satırda ne olduğu yazar.
3. **İlanları yazdır** de, her birini oku ve onayla.
4. Fiyat değişince Excel'i güncelleyip yeniden bırak. Onaylı ilanlardan yanlış kalanlar ana sayfaya düşer.

5. Müşteriden gelen mesajı **Müşteriler** sayfasına yapıştır, ofis kurallarını **Ofise sor** sayfasına PDF ya da yazı dosyası olarak ekle.

İlanları hazır şablon yazar: doğru ama sıradan. Daha akıcı metin için **Yönetim** sayfasından Claude anahtarı girilir; o zaman evin bilgileri, müşteri mesajı ve sorulan belge bölümü Anthropic'e gönderilir. Mesajdaki kimlik no, telefon, IBAN, e-posta ve plaka önce gizlenir, **kişi adları gizlenmez**. Kayıtlar senin bilgisayarında durur.

**Ofisteki herkes için** bir sunucuya Docker ile kurulur:

```bash
docker compose up -d
docker compose logs      # ilk kurulum adresi ve kodu burada yazar
```

Program yalnızca o makineden açılır. Ağa açarken önüne https sağlayan nginx ya da Caddy koy, ayarları `.env.example` dosyasında. Parolanı unutursan: `python -m ilan_yazari parola KULLANICI`.

## Nasıl çalışır

```mermaid
flowchart LR
  A[Excel listesi] --> B[İlan yazılır] --> C{Denetçi}
  C -- yanlış var --> D[Kırmızı çizer,<br>doğrusunu önerir] --> C
  C -- temiz --> E[İnsan okur,<br>onaylar] --> F[Yayına hazır]
  F -- ev bilgisi değişti --> C
```

```mermaid
flowchart LR
  A[Müşteri mesajı] --> B[Kurallar ya da Claude<br>isteği çıkarır] --> C[Kod evlerle<br>eşleştirir] --> D[Hazır cevap,<br>insan gönderir]
  E[Ofis sorusu] --> F{Belgede<br>var mı?} -- var --> G[Cevap ve kaynağı]
  F -- yok --> H[Broker'a sor]
```

| Dosya | Görevi |
| --- | --- |
| `denetci.py` | Metindeki her sayıyı ve özelliği evin bilgisiyle karşılaştırır |
| `yazar.py`, `istemler/` | Şablon ya da Claude ile yazar, yanlış varsa Claude'a geri gönderir |
| `musteri.py` | Müşteri isteğini anlar, evlerle eşleştirir, cevabı hazırlar |
| `arama.py`, `cevap.py` | Ofis belgelerinde arar, kaynağıyla cevaplar |
| `maskeleme.py` | Kişisel bilgiyi Claude'a gitmeden gizler |
| `aktar.py` | Excel ve CSV |
| `rehber.py` | Yapılacak işler |
| `depo.py`, `vt.py` | Evler, ilanlar, onaylar, geçmiş |
| `hesap.py`, `calistir.py` | Kurulum, giriş, başlatma |

## Tasarım kararları

- **Denetçi model kullanmaz.** Modelin hatasını başka bir modele sormak yerine sayılar ve özellikler kuralla kontrol edilir. Sonuç hep aynı çıkar, ücretsizdir.
- **Olumsuz cümle anlaşılır.** "Binada havuz bulunmuyor" uydurma sayılmaz.
- **Müşteriye giden bilgiyi model yazmaz.** Model yalnızca isteği çıkarır. Fiyat, oda ve uygunluk kayıttan gelir.
- **Kaynaksız cevap gösterilmez.** Eşleşme zayıfsa modele hiç sorulmaz, "belgelerde yok" denir.
- **Prompt'lar sürümlü.** Komutlar sayfasında yeni sürüm eklenir, ölçülür, sonra seçilir. Eskisi silinmez.
- **Fark şans mı?** Karşılaştırma, iki prompt'un farkını McNemar kesin testiyle sınar. Üç evde iyi görünmek yetmez.
- **Etik sınır kuralda.** Kazanç garantisi ve "son fırsat" gibi baskı dili reddedilir.

## Ölçüm

`python degerlendir.py` doğru metinlere bilerek hata ekler:

| Eklenen hata | Yakalanan |
| --- | --- |
| Yanlış metrekare, yanlış oda sayısı | 18/18, 18/18 |
| Yanlış kat, yanlış fiyat | 12/12, 12/12 |
| "15,5 milyon" gibi yazılmış yanlış fiyat | 18/18 |
| Uydurma özellik (havuz, asansör...) ve tadilat | 18/18, 18/18 |
| Uydurma mesafe, kazanç sözü | 18/18, 18/18 |
| **Listede olmayan iddia** ("sokak çok sessiz") | **0/18** |
| Doğru metinde boş alarm | 0/18 |

Sondan bir önceki satır denetçinin açık noktasıdır: yalnızca bildiği 23 özelliği arar. Bu yüzden insan okumadan ilan onaylanmaz.

Müşteri mesajını kurallarla anlama, elle yazılmış 20 mesajda:

| Alan | Doğru |
| --- | --- |
| Ne istediği, satılık mı kiralık mı, ilçe, oda, bütçe | her biri 19/20 |
| İlan numarası | 20/20 |

Mesajları kuralları yazan kişi yazdı, gerçek müşteri mesajlarında sonuç daha düşük çıkabilir. Kaçırdıkları: "3 oda 1 salon", "on iki milyon", kesme işaretsiz "kadıköyde", "Kira olacak".

## Sınırlar

- Örnek evler, müşteriler ve **ofis kuralları uydurma**. Kendi kurallarını yüklemeden kullanma.
- Claude ile yazma yolu sahte cevaplarla test edildi. İki prompt'un gerçek modelle karşılaştırması yapılmadı; `python degerlendir.py --istem v2 v3` bunu yapar, anahtar ve ücret gerektirir.
- İlan sitelerine doğrudan bağlanmaz. Onaylı metin kopyalanır ya da Excel olarak indirilir.
- WhatsApp ya da e-postaya kendisi bağlanmaz, mesaj yapıştırılır. Mesaj göndermez, cevabı kişi gönderir.
- Fotoğraf yönetmez.

## Geliştirme

```bash
pip install -r requirements-gelistirme.txt
pytest
```

Yazı tipi: Fira Sans (SIL Open Font License).
