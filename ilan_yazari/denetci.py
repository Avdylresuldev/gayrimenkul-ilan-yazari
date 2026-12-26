"""İlan metnindeki iddiaları portföy verisiyle karşılaştırır.

Dil modeli akıcı yazar ama olmayan bir havuzu da ekleyebilir. Bu denetçi model
kullanmaz: metindeki sayıları ve özellikleri bulur, veride karşılığı yoksa söyler.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# kısa ad: (ilanda yazılışı, metinde aranan desen)
OZELLIK = {
    "asansor": ("asansör", r"asansör"), "otopark": ("otopark", r"otopark|garaj"),
    "balkon": ("balkon", r"balkon|teras"), "bahce": ("bahçe", r"bahçe"), "havuz": ("havuz", r"havuz"),
    "guvenlik": ("güvenlik", r"güvenlik"), "kamera": ("kamera sistemi", r"kamera"),
    "esyali": ("eşya", r"\beşyalı|\beşya\w* (?:da |de )?(?:var|dahil)"),
    "deniz_manzarasi": ("deniz manzarası", r"deniz(e)? (manzara|gör|nazır)"),
    "ebeveyn_banyosu": ("ebeveyn banyosu", r"ebeveyn banyo"), "giyinme_odasi": ("giyinme odası", r"giyinme oda"),
    "yerden_isitma": ("yerden ısıtma", r"yerden ısıtma"), "kombi": ("kombi", r"kombi"),
    "merkezi_isitma": ("merkezi ısıtma", r"merkezi (?:ısıtma|sistem)"), "klima": ("klima", r"klima"),
    "somine": ("şömine", r"şömine"), "ankastre": ("ankastre mutfak", r"ankastre"), "kiler": ("kiler", r"\bkiler"),
    "spor_salonu": ("spor salonu", r"spor salon|fitness"), "sauna": ("sauna", r"sauna|hamam"),
    "cocuk_parki": ("çocuk parkı", r"çocuk (?:parkı|oyun)"), "jenerator": ("jeneratör", r"jeneratör"),
    "tadilatli": ("yakın zamanda tadilat", r"tadilat|yenilen(?:di|miş|en)|restore"),
}
OZELLIKLER = {k: desen for k, (_, desen) in OZELLIK.items()}
OZELLIK_ADI = {k: ad for k, (ad, _) in OZELLIK.items()}
YERLER = ("metrobüs", "metro", "marmaray", "tramvay", "otobüs", "okul", "üniversite", "sahil", "hastane", "market",
          "avm", "park", "havalimanı")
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
    islem: str = "satılık"
    mahalle: str = ""
    net_m2: int = 0
    aidat: int = 0
    notlar: str = ""  # ofisin kendi eklediği doğru bilgi; metinde geçmesine izin verilir


def kucult(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def bas_harf(s: str) -> str:
    return ("İ" if s[0] == "i" else s[0].upper()) + s[1:]


def _sayi(s: str) -> int:
    return SAYILAR.get(s) or int(s.replace(".", ""))


@dataclass(frozen=True)
class Sorun:
    mesaj: str
    yap: str  # düğmede yazan ya da kişiye söylenen
    parca: str = ""  # metindeki yanlış yer, aynen
    duzgun: str | None = None  # parca yerine yazılacak; None: program düzeltemez, kişi karar verir

    def __str__(self) -> str:
        return self.mesaj


def _binlik(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def denetle(metin: str, ev: Ev, azami_kelime: int = 120) -> list[Sorun]:
    """Sorunları döndürür. Boş liste: metin veriyle uyumlu."""
    # Küçük harfe çevirme uzunluğu değiştirmez, bu yüzden bulunan yer asıl metinde de aynı yerdedir.
    m, notlar, s = kucult(metin), kucult(ev.notlar), []
    rakam = r"(\d+(?:\.\d{3})*|" + "|".join(SAYILAR) + r")"

    def yanlis(e: re.Match[str], ad: str, dogru: Any, yazilan: str = "", neden: str = "") -> None:
        """e[1] yanlış değerdir; yalnızca o kısım doğrusuyla değişir."""
        i, son = e.span()
        yeni = metin[i:e.start(1)] + str(dogru) + metin[e.end(1):son] if dogru not in ("", None) else None
        s.append(Sorun(f"{ad} {yazilan or metin[e.start(1):e.end(1)]} yazılmış, "
                       + (neden or f"doğrusu {dogru}{yazilan[len(e[1]):]}"),
                       f"“{yeni}” yap" if yeni else "Metinden çıkar", metin[i:son], yeni))

    for e in re.finditer(r"(?<![\d.,])(\d(?:[.,]5)?\s?\+\s?\d)\b", m):
        if e[1].replace(" ", "").replace(",", ".") != ev.oda.replace(",", "."):
            yanlis(e, "Oda sayısı", ev.oda, neden="" if ev.oda else "veride oda bilgisi yok")
    for e in re.finditer(r"(\d+(?:\.\d{3})*)\s?(?:m2|m²|metrekare)", m):
        if _sayi(e[1]) not in (ev.m2, ev.net_m2):
            yanlis(e, "Alan", ev.m2, f"{e[1]} m²")
    for e in re.finditer(r"(\d+)\.\s?kat(?!lı)", m):
        if int(e[1]) != ev.kat:
            yanlis(e, "Kat", ev.kat)
    for e in re.finditer(rf"\b{rakam} katlı", m):
        if _sayi(e[1]) != ev.bina_kat:
            yanlis(e, "Bina kat sayısı", ev.bina_kat)
    for e in re.finditer(rf"\b{rakam} (?:yıllık|yaşında)", m):
        if _sayi(e[1]) != ev.bina_yasi:
            yanlis(e, "Bina yaşı", ev.bina_yasi)
    for e in re.finditer(r"(\d+(?:\.\d{3})+)\s?(?:tl|₺|lira)", m):
        if _sayi(e[1]) not in (ev.fiyat, ev.aidat) and e[1] not in notlar:
            yanlis(e, "Fiyat", _binlik(ev.fiyat), f"{e[1]} TL")
    for e in re.finditer(r"(\d+(?:[.,]\d+)?\s?milyon)", m):
        if round(float(re.sub(r"\s?milyon", "", e[1]).replace(",", ".")) * 1_000_000) != ev.fiyat:
            yanlis(e, "Fiyat", _binlik(ev.fiyat))
    ters = "kiralık" if ev.islem == "satılık" else "satılık"
    for e in re.finditer(f"({ters})", m):
        yanlis(e, "İlan türü", ev.islem)
    for e in re.finditer(rf"\b(?:{'|'.join(YERLER)})\w*\s+(?:yürüyerek\s+)?(\d+) dakika", m):
        yer = next(y for y in YERLER if e[0].startswith(y))
        if ev.yakin.get(yer) != int(e[1]):
            yanlis(e, bas_harf(yer), ev.yakin.get(yer), f"{e[1]} dakika",
                   "" if yer in ev.yakin else "veride bu bilgi yok")

    # Bahçelievler, Havuzbaşı gibi yer adları özellik sanılmasın: aynı uzunlukta boşlukla örtülür.
    ortulu = m
    for ad in filter(None, (kucult(ev.ilce), kucult(ev.mahalle))):
        ortulu = ortulu.replace(ad, " " * len(ad))
    for c in re.finditer(r"[^.!?;]*(?:[.!?;](?!\s|$)[^.!?;]*)*[.!?;]?", ortulu):
        cumle = metin[c.start():c.end()].strip()
        if not cumle:
            continue
        for ad, desen in OZELLIKLER.items():
            if not re.search(desen, c[0]):
                continue
            var = not re.search(OLUMSUZ, c[0])
            if var and ad not in ev.ozellikler and not re.search(desen, notlar):
                s.append(Sorun(f"Veride olmayan özellik: {OZELLIK_ADI[ad]}", "Evde varsa bilgilere ekle, yoksa çıkar",
                               metin[c.start():c.end()][re.search(desen, c[0]).start():re.search(desen, c[0]).end()]))
            elif not var and ad in ev.ozellikler:
                s.append(Sorun(f"Var olan özellik yok denmiş: {OZELLIK_ADI[ad]}", "Cümleyi sil", cumle, ""))
        for desen, ad in YASAK.items():
            if re.search(desen, c[0]):
                s.append(Sorun(f"Kullanılmaması gereken ifade: {ad}", "Cümleyi sil", cumle, ""))
    if (e := re.search(r"sıfır (?:bina|daire|ev)", m)) and ev.bina_yasi > 0:
        s.append(Sorun(f"Sıfır bina yazılmış, bina {ev.bina_yasi} yaşında", "Metinden çıkar", metin[e.start():e.end()]))
    if (n := len(metin.split())) > azami_kelime:
        s.append(Sorun(f"Metin {n} kelime, sınır {azami_kelime}", "Kısalt"))
    if kucult(ev.ilce) not in m:
        s.append(Sorun(f"İlçe adı geçmiyor: {ev.ilce}", "Metne ekle"))
    return list({x.mesaj: x for x in reversed(s)}.values())[::-1]


def duzelt(metin: str, s: Sorun) -> str:
    """Programın bildiği doğruyu yazar; boş düzeltme cümleyi siler."""
    if s.duzgun is None or s.parca not in metin:
        return metin
    return re.sub(r"\s{2,}", " ", metin.replace(s.parca, s.duzgun)).strip()


def isaretli(metin: str, sorunlar: list[Sorun]) -> list[tuple[str, str]]:
    """Metni (parça, sorun) listesine böler; sorunu olmayan parçanın ikincisi boştur."""
    araliklar: list[tuple[int, int, str]] = []
    for s in sorunlar:
        i = metin.find(s.parca) if s.parca else -1
        if i >= 0 and not any(i < b and a < i + len(s.parca) for a, b, _ in araliklar):
            araliklar.append((i, i + len(s.parca), s.mesaj))
    parcalar, son = [], 0
    for a, b, mesaj in sorted(araliklar):
        parcalar += [(metin[son:a], ""), (metin[a:b], mesaj)]
        son = b
    return [p for p in [*parcalar, (metin[son:], "")] if p[0]]
