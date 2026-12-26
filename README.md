# Gayrimenkul İlan Yazarı

Portföy bilgisinden ilan metni yazar ve yayına gitmeden önce metindeki her iddiayı veriyle karşılaştırır. Model olmayan bir havuz eklerse metin geri döner.

*Writes property listings from structured data, then fact-checks every claim against that data. Text with an invented feature goes back to the model, never to publication.*

![İlan ekranı](docs/ekran.png)

## Çalıştır

```bash
pip install -r requirements.txt
python -m ilan_yazari.web      # http://127.0.0.1:5003
```

API anahtarı yoksa metni basit bir şablon yazar; metin kutusunu elle değiştirip denetçiyi deneyebilirsiniz. `ANTHROPIC_API_KEY` tanımlıysa Claude yazar.

## Nasıl çalışır

```mermaid
flowchart LR
  A[Ev bilgisi] --> B[Model yazar] --> C{Denetçi}
  C -- temiz --> D[Yayınlanabilir]
  C -- sorunlu --> E[Sorunlar modele<br>geri gider]
  E --> B
  C -- üç denemede<br>düzelmedi --> F[İnsana kalır]
```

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
| Yanlış metrekare | 18/18 |
| Yanlış oda sayısı | 18/18 |
| Yanlış kat | 12/12 |
| Yanlış fiyat | 12/12 |
| Uydurma özellik (havuz, asansör...) | 18/18 |
| Uydurma mesafe | 18/18 |
| Kazanç sözü | 18/18 |
| **Listede olmayan iddia** ("mutfak yenilendi") | **0/18** |
| Doğru metinde boş alarm | 0/18 |

Son satırdan bir önceki, denetçinin açık noktasıdır: yalnızca bildiği özellikleri arar. Bu tür iddialar için yayından önce insan okuması gerekir.

İlk ölçümde uydurma özellik 17/18 çıkmıştı. Bakınca iki hata bulundu: "eşya da var" kalıbı tanınmıyordu ve bir özellik için yalnızca ilk cümle inceleniyordu. İkisi de düzeltildi ve test eklendi.

## Sınırlar

- Portföydeki evler uydurma.
- İki prompt gerçek modelle henüz karşılaştırılmadı. `python degerlendir.py --istem v1 v2` bunu yapar, API anahtarı ve ücret gerektirir.

## Test

```bash
pip install pytest && pytest
```
