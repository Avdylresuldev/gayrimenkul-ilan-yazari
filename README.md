# İlan Yazarı

Emlak ofisinin ev listesinden ilan yazar ve metni evin bilgileriyle karşılaştırır. **Yanlış yazılan yeri metnin içinde kırmızıyla çizer, doğrusunu tek tuşla yazar.** Fiyat değişince yayındaki ilanın artık yanlış olduğunu da söyler.

*Writes property listings from an Excel sheet, strikes out every wrong claim in red and fixes it with one click. When a price changes, it tells you which live listing is now wrong. Runs on your own computer.*

![İlan sayfası](docs/ilan.png)

## Hemen dene

**Windows, hiçbir şey kurmadan:**

1. [IlanYazari.exe dosyasını indir](https://github.com/Avdylresuldev/gayrimenkul-ilan-yazari/releases/latest/download/IlanYazari.exe).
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

![Ana sayfa](docs/bugun.png)

## Kendi ofisinde kullan

1. Programı aç, **2** yaz. Ofis adını, kullanıcı adını ve parolanı gir.
2. Boş Excel şablonunu indir, evlerini yaz ve dosyayı ana sayfadaki kutuya bırak. Yanlış satır diğerlerini durdurmaz; hangi satırda ne olduğu yazar.
3. **İlanları yazdır** de, her birini oku ve onayla.
4. Fiyat değişince Excel'i güncelleyip yeniden bırak. Onaylı ilanlardan yanlış kalanlar ana sayfaya düşer.

İlanları hazır şablon yazar: doğru ama sıradan. Daha akıcı metin için **Yönetim** sayfasından Claude anahtarı girilir; o zaman evin bilgileri Anthropic'e gönderilir. Kayıtlar senin bilgisayarında durur.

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

| Dosya | Görevi |
| --- | --- |
| `denetci.py` | Metindeki her sayıyı ve özelliği evin bilgisiyle karşılaştırır |
| `yazar.py`, `istemler/` | Şablon ya da Claude ile yazar, yanlış varsa Claude'a geri gönderir |
| `aktar.py` | Excel ve CSV |
| `rehber.py` | Yapılacak işler |
| `depo.py`, `vt.py` | Evler, ilanlar, onaylar, geçmiş |
| `hesap.py`, `calistir.py` | Kurulum, giriş, başlatma |

## Tasarım kararları

- **Denetçi model kullanmaz.** Modelin hatasını başka bir modele sormak yerine sayılar ve özellikler kuralla kontrol edilir. Sonuç hep aynı çıkar, ücretsizdir.
- **Olumsuz cümle anlaşılır.** "Binada havuz bulunmuyor" uydurma sayılmaz.
- **Prompt'lar dosyada, sürümlü.** `istemler/v1.md` ve `v2.md` aynı evlerde karşılaştırılabilir.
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

## Sınırlar

- Örnek evler uydurma.
- Claude ile yazma yolu sahte cevaplarla test edildi. İki prompt'un gerçek modelle karşılaştırması yapılmadı; `python degerlendir.py --istem v2 v3` bunu yapar, anahtar ve ücret gerektirir.
- İlan sitelerine doğrudan bağlanmaz. Onaylı metin kopyalanır ya da Excel olarak indirilir.
- Fotoğraf yönetmez.

## Geliştirme

```bash
pip install -r requirements-gelistirme.txt
pytest
```

Yazı tipi: Fira Sans (SIL Open Font License).
