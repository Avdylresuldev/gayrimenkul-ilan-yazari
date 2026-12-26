"""İlan metnindeki iddiaları portföy verisiyle karşılaştırır.

Dil modeli akıcı yazar ama olmayan bir havuzu da ekleyebilir. Bu denetçi model
kullanmaz: metindeki sayıları ve özellikleri bulur, veride karşılığı yoksa söyler.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

OZELLIKLER = {
    "asansor": r"asansör", "otopark": r"otopark|garaj", "balkon": r"balkon|teras", "havuz": r"havuz",
    "guvenlik": r"güvenlik", "esyali": r"\beşyalı|\beşya\w* (?:da |de )?(?:var|dahil)",
    "deniz_manzarasi": r"deniz(e)? (manzara|gör|nazır)",
    "ebeveyn_banyosu": r"ebeveyn banyo", "yerden_isitma": r"yerden ısıtma",
}
OZELLIK_ADI = {"asansor": "asansör", "otopark": "otopark", "balkon": "balkon", "havuz": "havuz",
               "guvenlik": "güvenlik", "esyali": "eşya", "deniz_manzarasi": "deniz manzarası",
               "ebeveyn_banyosu": "ebeveyn banyosu", "yerden_isitma": "yerden ısıtma"}
OLUMSUZ = r"\b(yok|yoktur|değil|bulunmuyor|bulunmamaktadır|bulunmaz|hariç)\b"
YASAK = {
    r"garanti(li)? (kazanç|getiri|kira)": "kazanç garantisi",
    r"kesin(likle)? değer kazan": "değer artışı sözü",
    r"kaçırılmayacak|son fırsat|acele edin": "baskı dili",
    r"(?<!\d)(?:\+90|0)[ .-]?5\d{2}[ .-]?\d{3}[ .-]?\d{2}[ .-]?\d{2}": "telefon numarası",
}
SAYILAR = {"bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "yedi": 7, "sekiz": 8, "dokuz": 9, "on": 10}


@dataclass(frozen=True)
class Ev:
    no: str
    ilce: str
    tur: str
    oda: str
    m2: int
    kat: int
    bina_kat: int
    bina_yasi: int
    fiyat: int
    ozellikler: list[str] = field(default_factory=list)
    yakin: dict[str, int] = field(default_factory=dict)


def _kucult(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def _sayi(s: str) -> int:
    return SAYILAR.get(s) or int(s.replace(".", ""))


def denetle(metin: str, ev: Ev, azami_kelime: int = 120) -> list[str]:
    """Sorunları döndürür. Boş liste: metin veriyle uyumlu."""
    m, s = _kucult(metin), []
    rakam = r"(\d+(?:\.\d{3})*|" + "|".join(SAYILAR) + r")"

    for x in set(re.findall(r"\b(\d\s?\+\s?\d)\b", m)):
        if x.replace(" ", "") != ev.oda:
            s.append(f"Oda sayısı {x} yazılmış, doğrusu {ev.oda}")
    for x in set(re.findall(r"(\d+(?:\.\d{3})*)\s?(?:m2|m²|metrekare)", m)):
        if _sayi(x) != ev.m2:
            s.append(f"Alan {x} m² yazılmış, doğrusu {ev.m2} m²")
    for x in set(re.findall(r"(\d+)\.\s?kat(?!lı)", m)):
        if int(x) != ev.kat:
            s.append(f"Kat {x} yazılmış, doğrusu {ev.kat}")
    for x in set(re.findall(rf"\b{rakam} katlı", m)):
        if _sayi(x) != ev.bina_kat:
            s.append(f"Bina {x} katlı yazılmış, doğrusu {ev.bina_kat}")
    for x in set(re.findall(rf"\b{rakam} (?:yıllık|yaşında)", m)):
        if _sayi(x) != ev.bina_yasi:
            s.append(f"Bina yaşı {x} yazılmış, doğrusu {ev.bina_yasi}")
    if re.search(r"sıfır (bina|daire|ev)", m) and ev.bina_yasi > 0:
        s.append(f"Sıfır bina yazılmış, bina {ev.bina_yasi} yaşında")
    for x in set(re.findall(r"(\d+(?:\.\d{3})+)\s?(?:tl|₺|lira)", m)):
        if _sayi(x) != ev.fiyat:
            s.append(f"Fiyat {x} TL yazılmış, doğrusu {ev.fiyat:,} TL".replace(",", "."))

    cumleler = re.split(r"(?<=[.!?])\s+|;", m)
    for ad, desen in OZELLIKLER.items():
        for c in cumleler:
            if not re.search(desen, c):
                continue
            var = not re.search(OLUMSUZ, c)
            if var and ad not in ev.ozellikler:
                s.append(f"Veride olmayan özellik: {OZELLIK_ADI[ad]}")
            elif not var and ad in ev.ozellikler:
                s.append(f"Var olan özellik yok denmiş: {OZELLIK_ADI[ad]}")

    for yer, dakika in re.findall(r"(metro|okul|sahil|hastane|market)\w*\s+(?:yürüyerek\s+)?(\d+) dakika", m):
        if ev.yakin.get(yer) != int(dakika):
            dogru = f"doğrusu {ev.yakin[yer]} dakika" if yer in ev.yakin else "veride bu bilgi yok"
            s.append(f"{yer.capitalize()} {dakika} dakika yazılmış, {dogru}")

    s += [f"Kullanılmaması gereken ifade: {ad}" for desen, ad in YASAK.items() if re.search(desen, m)]
    if (n := len(metin.split())) > azami_kelime:
        s.append(f"Metin {n} kelime, sınır {azami_kelime}")
    if _kucult(ev.ilce) not in m:
        s.append(f"İlçe adı geçmiyor: {ev.ilce}")
    return list(dict.fromkeys(s))
