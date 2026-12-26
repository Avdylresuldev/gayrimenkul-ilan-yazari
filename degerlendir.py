"""Üç ayrı ölçüm.

python degerlendir.py                    denetçiyi ölçer: doğru metne bilerek hata eklenir, yakalıyor mu?
                                         müşteri mesajını kurallar ne kadar doğru anlıyor?
python degerlendir.py --istem v1 v2      iki prompt'u Claude ile karşılaştırır (API anahtarı ve ücret gerekir)
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Callable
from math import comb
from pathlib import Path

from ilan_yazari import ClaudeYazari, Ev, SablonYazari, denetle, portfoy
from ilan_yazari.denetci import OZELLIK_ADI
from ilan_yazari.musteri import kurallarla_anla

# Şablondan farklı kurulmuş, doğru bilgi içeren metinler: boş alarm burada ortaya çıkar.
SERBEST: list[Callable[[Ev], str]] = [
    lambda e: SablonYazari().yaz(e),
    lambda e: (f"{e.ilce} semtinde {e.oda} planlı bu {e.tur}, {e.m2} metrekare alanıyla rahat bir yaşam sunuyor. "
               f"Ev {e.kat}. katta. " + "".join(f"{y.capitalize()} yürüyerek {d} dakika. " for y, d in e.yakin.items())
               + f"Satış fiyatı {e.fiyat:,} TL.".replace(",", ".")),
    lambda e: (f"{e.ilce} içinde satılık {e.oda}. "
               + ("" if "havuz" in e.ozellikler else "Binada havuz bulunmuyor. ")
               + ("" if "asansor" in e.ozellikler else "Asansör yok. ") + f"{e.m2} m² kullanım alanı."),
]


def _m2(t: str, e: Ev) -> str:
    return re.sub(rf"\b{e.m2}(?= ?(m²|metrekare))", str(e.m2 + 15), t)


HATALAR: dict[str, Callable[[str, Ev], str]] = {
    "yanlış metrekare": _m2,
    "yanlış oda sayısı": lambda t, e: t.replace(e.oda, "6+1"),
    "yanlış kat": lambda t, e: t.replace(f"{e.kat}. kat", f"{e.kat + 2}. kat"),
    "yanlış fiyat": lambda t, e: t.replace(f"{e.fiyat:,}".replace(",", "."), f"{e.fiyat + 500000:,}".replace(",", ".")),
    "uydurma özellik": lambda t, e: t + " " + next(
        f"Dairede {ad} de var." for o, ad in OZELLIK_ADI.items() if o not in e.ozellikler and ad not in t.lower()),
    "uydurma mesafe": lambda t, e: t + (" Hastane 2 dakika." if e.yakin.get("hastane") != 2 else ""),
    "kazanç sözü": lambda t, e: t + " Garantili kazanç sağlar.",
    "tadilat iddiası": lambda t, e: t + " Mutfak geçen yıl yenilendi.",
    "milyonla yanlış fiyat": lambda t, e: t + f" Fiyatı {e.fiyat // 1_000_000 + 1},5 milyon TL.",
    # Denetçinin bilmediği türden iddia: burada zayıf olduğu görülür.
    "listede olmayan iddia": lambda t, e: t + " Sokak çok sessiz ve daire bütün gün güneş alıyor.",
}


def denetci_olc() -> tuple[dict[str, tuple[int, int]], int, int]:
    metinler = [(f(e), e) for e in portfoy() for f in SERBEST]
    bos_alarm = sum(bool(denetle(t, e)) for t, e in metinler)
    sonuc = {}
    for ad, boz in HATALAR.items():
        bozuk = [(boz(t, e), e) for t, e in metinler if boz(t, e) != t]
        sonuc[ad] = (sum(bool(denetle(t, e)) for t, e in bozuk), len(bozuk))
    return sonuc, bos_alarm, len(metinler)


def mesaj_olc() -> tuple[dict[str, tuple[int, int]], list[str]]:
    """Elle yazılmış mesajlarda alan alan doğruluk ve yanlışların listesi."""
    ornekler = json.loads((Path(__file__).parent / "veri" / "mesaj_sinama.json").read_text(encoding="utf-8"))
    dogru: dict[str, list[bool]] = {}
    yanlis = []
    for o in ornekler:
        istek = kurallarla_anla(o["metin"])[0]
        for alan in ("niyet", "islem", "ilceler", "oda", "butce", "ilan_no"):
            beklenen = o.get(alan, type(getattr(istek, alan))())
            tamam = getattr(istek, alan) == beklenen
            dogru.setdefault(alan, []).append(tamam)
            if not tamam:
                yanlis.append(f"{alan}: {getattr(istek, alan) or 'boş'}, doğrusu {beklenen or 'boş'} | {o['metin']}")
    return {a: (sum(d), len(d)) for a, d in dogru.items()}, yanlis


def isaret_testi(a: list[bool], b: list[bool]) -> float:
    """Aynı evlerde iki prompt'un farkı şans eseri olabilir mi? (iki yönlü McNemar kesin testi)"""
    yalniz_a = sum(x and not y for x, y in zip(a, b, strict=True))
    yalniz_b = sum(y and not x for x, y in zip(a, b, strict=True))
    n = yalniz_a + yalniz_b
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(comb(n, k) for k in range(min(yalniz_a, yalniz_b) + 1)) / 2**n)


def istem_karsilastir(a: str, b: str, tekrar: int = 3) -> None:
    sonuc = {}
    for ad in (a, b):
        yazar = ClaudeYazari(ad)
        sonuc[ad] = [not denetle(yazar.yaz(e), e) for e in portfoy() for _ in range(tekrar)]
        print(f"{ad}: ilk denemede temiz çıkan metin {sum(sonuc[ad])}/{len(sonuc[ad])}")
    print(f"Farkın şans eseri olma olasılığı (p): {isaret_testi(sonuc[a], sonuc[b]):.3f}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--istem", nargs=2, metavar=("A", "B"))
    a = p.parse_args()
    if a.istem:
        istem_karsilastir(*a.istem)
    else:
        sonuc, bos, toplam = denetci_olc()
        for ad, (yakalanan, n) in sonuc.items():
            print(f"{ad:<24}{yakalanan:>3}/{n}")
        print(f"{'doğru metinde boş alarm':<24}{bos:>3}/{toplam}")
        alanlar, yanlis = mesaj_olc()
        print("\nmüşteri mesajı, doğru anlaşılan")
        for ad, (d, n) in alanlar.items():
            print(f"{ad:<24}{d:>3}/{n}")
        print(*yanlis, sep="\n")
