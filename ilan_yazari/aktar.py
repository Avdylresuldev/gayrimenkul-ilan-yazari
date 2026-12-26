"""Excel ve CSV: portföyü içeri alır, onaylı ilanları dışarı verir."""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from .denetci import OZELLIK, YERLER, Ev, _kucult

# Excel başlığı → alan adı. Aynı sıra boş şablonda ve ev ekleme formunda da kullanılır.
SUTUNLAR = {
    "İlan No": "no", "İşlem": "islem", "İlçe": "ilce", "Mahalle": "mahalle", "Tür": "tur", "Oda": "oda",
    "Brüt m²": "m2", "Net m²": "net_m2", "Kat": "kat", "Bina kat sayısı": "bina_kat", "Bina yaşı": "bina_yasi",
    "Fiyat (TL)": "fiyat", "Aidat (TL)": "aidat", "Özellikler": "ozellikler", "Yakın yerler": "yakin",
    "Notlar": "notlar",
}
ORNEK_SATIR = ["PRT-1", "satılık", "Kadıköy", "Moda", "daire", "3+1", 125, 110, 4, 8, 6, 14500000, 2500,
               "asansör, otopark, balkon", "metro 7, sahil 12", ""]
KATLAR = {"zemin": 0, "giriş": 0, "bahçe katı": 0, "bodrum": -1}


class SatirHatasi(ValueError):
    pass


@dataclass
class Okuma:
    evler: list[Ev] = field(default_factory=list)
    hatalar: list[str] = field(default_factory=list)


def _sade(s: Any) -> str:
    return re.sub(r"[^a-zçğıöşü0-9²]", "", _kucult(str(s or "")))


def _tam_sayi(deger: Any, ad: str, zorunlu: bool = False) -> int:
    """14500000, "14.500.000 TL" ve "14.500.000,00" aynı sayıdır."""
    s = str(deger if deger is not None else "").strip()
    if isinstance(deger, float):
        return round(deger)
    s = re.sub(r"(tl|₺|m²|m2|\s)", "", s.lower())
    s = re.sub(r"[.,]\d{1,2}$", "", s).replace(".", "").replace(",", "")
    if not s and not zorunlu:
        return 0
    if not re.fullmatch(r"-?\d+", s):
        raise SatirHatasi(f"{ad} sayı olmalı, yazılan: {deger if deger not in (None, '') else 'boş'}")
    return int(s)


def ev_cevir(ham: Mapping[str, Any]) -> tuple[Ev, list[str]]:
    """Kişinin yazdığı satırı Ev'e çevirir. (ev, uyarılar) döndürür, okunamazsa SatirHatasi verir."""
    al = {a: str(ham.get(a) if ham.get(a) is not None else "").strip() for a in SUTUNLAR.values()}
    if not al["no"] or not al["ilce"]:
        raise SatirHatasi("İlan no ve ilçe boş olamaz")
    islem = _kucult(al["islem"] or "satılık")
    if islem not in ("satılık", "kiralık"):
        raise SatirHatasi(f"İşlem satılık ya da kiralık olmalı, yazılan: {al['islem']}")
    oda = al["oda"].replace(" ", "").replace(",", ".")
    if oda and not re.fullmatch(r"\d(\.5)?\+\d", oda):
        raise SatirHatasi(f"Oda 3+1 gibi yazılmalı, yazılan: {al['oda']}")

    notlar, uyarilar, ozellikler = [al["notlar"]] if al["notlar"] else [], [], []
    for parca in filter(None, map(str.strip, re.split(r"[,;\n]", al["ozellikler"]))):
        kucuk = _kucult(parca)
        kod = next((k for k, (ad, desen) in OZELLIK.items() if kucuk == ad or re.search(desen, kucuk)), None)
        if kod:
            ozellikler.append(kod)
        else:  # tanınmayan özellik kaybolmasın: nota yazılır, metinde kullanılabilir
            notlar.append(parca)
            uyarilar.append(f"“{parca}” özellik listesinde yok, Notlar alanına yazıldı")
    yakin = {}
    for parca in filter(None, map(str.strip, re.split(r"[,;\n]", al["yakin"]))):
        m = re.fullmatch(r"(\D+?)\s*:?\s*(\d+)\s*(?:dk|dakika)?\.?", _kucult(parca))
        if not m or m[1] not in YERLER:
            raise SatirHatasi(f"Yakın yer “metro 7” gibi yazılmalı, yazılan: {parca}. "
                              f"Bilinen yerler: {', '.join(YERLER)}")
        yakin[m[1]] = int(m[2])

    kat = _kucult(al["kat"])
    ev = Ev(no=al["no"], ilce=al["ilce"], mahalle=re.sub(r"\s*(mah\.?|mahallesi)$", "", al["mahalle"], flags=re.I),
            tur=_kucult(al["tur"] or "daire"), oda=oda, islem=islem,
            m2=_tam_sayi(ham.get("m2"), "Brüt m²", True), net_m2=_tam_sayi(ham.get("net_m2"), "Net m²"),
            kat=KATLAR[kat] if kat in KATLAR else _tam_sayi(ham.get("kat"), "Kat"),
            bina_kat=_tam_sayi(ham.get("bina_kat"), "Bina kat sayısı"),
            bina_yasi=_tam_sayi(ham.get("bina_yasi"), "Bina yaşı"), fiyat=_tam_sayi(ham.get("fiyat"), "Fiyat", True),
            aidat=_tam_sayi(ham.get("aidat"), "Aidat"), ozellikler=list(dict.fromkeys(ozellikler)), yakin=yakin,
            notlar=". ".join(notlar))
    if ev.m2 <= 0 or ev.fiyat <= 0:
        raise SatirHatasi("m² ve fiyat sıfırdan büyük olmalı")
    if ev.bina_kat and ev.kat > ev.bina_kat:
        raise SatirHatasi(f"Kat ({ev.kat}) bina kat sayısından ({ev.bina_kat}) büyük")
    return ev, uyarilar


def _tablo(ad: str, icerik: bytes) -> Iterable[tuple[Any, ...]]:
    if ad.lower().endswith(".xlsx"):
        try:
            return load_workbook(io.BytesIO(icerik), read_only=True, data_only=True).active.iter_rows(values_only=True)
        except Exception as e:  # openpyxl bozuk dosyada çok farklı hatalar verir
            raise SatirHatasi("Excel dosyası açılamadı. Dosyayı Excel'de açıp yeniden kaydedin.") from e
    if not ad.lower().endswith(".csv"):
        raise SatirHatasi("Yalnızca .xlsx ve .csv dosyası yüklenebilir")
    try:
        metin = icerik.decode("utf-8-sig")
    except UnicodeDecodeError:
        metin = icerik.decode("cp1254", errors="replace")  # Türkçe Excel'in eski CSV biçimi
    ayrac = ";" if metin.partition("\n")[0].count(";") >= metin.partition("\n")[0].count(",") else ","
    return (tuple(r) for r in csv.reader(io.StringIO(metin), delimiter=ayrac))


def oku(ad: str, icerik: bytes) -> Okuma:
    """Hatalı satır diğerlerini engellemez; satır numarasıyla bildirilir."""
    satirlar, sonuc = iter(_tablo(ad, icerik)), Okuma()
    bilinen = {_sade(b): a for b, a in SUTUNLAR.items()} | {"m²": "m2", "fiyat": "fiyat", "aidat": "aidat"}
    basliklar = [bilinen.get(_sade(h)) for h in next(satirlar, ())]
    if eksik := [b for b, a in SUTUNLAR.items() if a in ("no", "ilce", "m2", "fiyat") and a not in basliklar]:
        raise SatirHatasi(f"Şu başlıklar bulunamadı: {', '.join(eksik)}. Boş şablonu indirip onu doldurun.")
    gorulen: set[str] = set()
    for sira, satir in enumerate(satirlar, 2):
        if not any(str(h).strip() for h in satir if h is not None):
            continue
        try:
            ev, uyarilar = ev_cevir({b: h for b, h in zip(basliklar, satir, strict=False) if b})
            if ev.no in gorulen:
                raise SatirHatasi(f"{ev.no} dosyada iki kez var")
            gorulen.add(ev.no)
            sonuc.evler.append(ev)
            sonuc.hatalar += [f"Satır {sira} alındı, ama {u}" for u in uyarilar]
        except SatirHatasi as e:
            sonuc.hatalar.append(f"Satır {sira} alınmadı: {e}")
    return sonuc


def form_degerleri(ev: Ev) -> dict[str, Any]:
    """Ev'i kişinin yazdığı biçime geri çevirir (form ve dışa aktarma)."""
    return {**{a: getattr(ev, a) for a in SUTUNLAR.values()}, "ozellikler": ", ".join(
        OZELLIK[o][0] for o in ev.ozellikler), "yakin": ", ".join(f"{y} {d}" for y, d in ev.yakin.items()),
        "net_m2": ev.net_m2 or "", "aidat": ev.aidat or ""}


def excel(satirlar: Iterable[list[Any]], ek_baslik: Iterable[str] = ()) -> bytes:
    kitap = Workbook()
    sayfa = kitap.active
    basliklar = [*SUTUNLAR, *ek_baslik]
    sayfa.append(basliklar)
    for h in sayfa[1]:
        h.font = Font(bold=True)
        sayfa.column_dimensions[h.column_letter].width = 60 if h.value == "İlan metni" else max(12, len(h.value) + 3)
    for satir in satirlar:
        sayfa.append(satir)
        for h in sayfa[sayfa.max_row]:
            if h.data_type == "f":  # "=" ile başlayan metin formül olarak çalışmasın
                h.data_type = "s"
    sayfa.freeze_panes = "A2"
    cikti = io.BytesIO()
    kitap.save(cikti)
    return cikti.getvalue()
