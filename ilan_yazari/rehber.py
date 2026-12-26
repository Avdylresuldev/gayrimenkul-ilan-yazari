"""Portföyün durumunu yapılacak işe çevirir. Metinler sabittir, model yazmaz."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Is:
    oncelik: int
    ev: dict[str, Any] | None  # None: birden çok evi ya da bir müşteriyi ilgilendiren iş
    baslik: str
    yap: str
    neden: str
    adimlar: list[str]
    mesaj: dict[str, Any] | None = None


def mesaj_isleri(mesajlar: list[dict[str, Any]]) -> list[Is]:
    sonuc = []
    for m in mesajlar:
        tam = sum(not u.uymayan for u in m["uyumlar"])
        baslik, yap, neden = {
            "sikayet": ("Müşteri şikâyet ediyor", "Bugün ara", "Bekleyen müşteri başka ofise gider."),
            "ilan": ("Müşteri ilanı soruyor", "Hazır cevabı gönder", "Cevap evin güncel fiyatıyla hazırlandı."),
            "randevu": ("Müşteri evi görmek istiyor", "Gün ve saat öner", "Bu müşteri karara yakındır."),
            "arama": (f"Müşteri ev arıyor, {tam} ev uyuyor" if tam else "Müşteri ev arıyor, tam uyan yok",
                      "Hazır cevabı gönder", "Uygunluk evlerin kayıtlı bilgisiyle kontrol edildi."),
        }.get(m["istek"].niyet, ("Müşteri mesajı cevap bekliyor", "Oku ve cevapla", "Program isteği anlayamadı."))
        sonuc.append(Is(0 if m["istek"].niyet == "sikayet" else 2, None, baslik, yap, neden,
                        ["Mesajı ve hazır cevabı oku.", "Cevabı kopyalayıp müşteriye gönder.", "“Cevaplandı” de."], m))
    return sonuc


def isler(evler: list[dict[str, Any]]) -> list[Is]:
    sonuc = []
    for s in evler:
        n = len(s["sorunlar"])
        if s["durum"] == "eskidi":
            sonuc.append(Is(1, s, "Yayındaki ilan artık yanlış", "Düzelt, onayla, yayındakini değiştir",
                            "Onaydan sonra ev bilgisi değişti. Eski ilan yayındaysa müşteri yanlış bilgi görüyor.",
                            ["Kırmızı yerleri düzelt.", "Metni oku ve yeniden onayla.",
                             "İlan sitesindeki metni yenisiyle değiştir."]))
        elif s["durum"] == "taslak" and n:
            sonuc.append(Is(2, s, "İlanda yanlış bilgi var" if n == 1 else f"İlanda {n} yanlış bilgi var",
                            "Kırmızı yerleri düzelt", "Metin, evin bilgileriyle uyuşmuyor. Bu hâliyle onaylanamaz.",
                            ["Kırmızı yerleri düzelt. Çoğu tek tuşla düzelir.", "Metni oku ve onayla."]))
        elif s["durum"] == "taslak":
            sonuc.append(Is(3, s, "İlan onayını bekliyor", "Oku ve onayla",
                            "Sayılar ve özellikler evin bilgileriyle uyuşuyor. Program her iddiayı tanımaz, "
                            "o yüzden son okuma senin.",
                            ["Metni baştan sona oku.", "“Okudum” kutusunu işaretleyip onayla."]))
    if yok := [s for s in evler if s["durum"] == "yok"]:
        sonuc.append(Is(4, None, f"{len(yok)} evin ilanı yazılmadı", "Hepsini yazdır",
                        "Bilgileri hazır, metni yok.", ["Aşağıdaki düğmeye bas, taslaklar yazılsın.",
                                                        "Sonra her birini oku ve onayla."]))
    return sorted(sonuc, key=lambda i: i.oncelik)
