"""Programın bütünü: kurulum, Excel, düzeltme, onay."""

import io
import re

import pytest
from openpyxl import Workbook, load_workbook

from ilan_yazari import Ev, denetle
from ilan_yazari.aktar import SUTUNLAR, SatirHatasi, ev_cevir, form_degerleri, oku
from ilan_yazari.aktar import excel as excel_yaz
from ilan_yazari.denetci import OZELLIK, duzelt, isaretli
from ilan_yazari.web import uygulama

KOD, PAROLA = "deneme-kodu", "uzun-bir-parola"
EV = Ev("T-1", "Bahçelievler", "daire", "3+1", 125, 4, 8, 6, 14_500_000, ["asansor"], {"metro": 7}, mahalle="Havuzbaşı",
        net_m2=110, aidat=2_500, notlar="Mutfak 2025'te yenilendi")
SATIR = {"no": "A-1", "ilce": "Kadıköy", "m2": "125", "fiyat": "14.500.000 TL"}


@pytest.fixture
def kurulu(tmp_path):
    app, _ = uygulama(tmp_path, KOD)
    c = app.test_client()
    c.post("/kurulum", data={"kod": KOD, "kurum": "Örnek Emlak", "ad": "Avdy", "parola": PAROLA, "parola2": PAROLA})
    return app, c


@pytest.fixture
def demo(tmp_path):
    return uygulama(tmp_path, demo=True)[0].test_client()


def excel(*satirlar):
    k, c = Workbook(), io.BytesIO()
    for s in satirlar:
        k.active.append(s)
    k.save(c)
    return c.getvalue()


def yolla(c, kimlik, islem, **veri):
    return c.post(f"/ev/{kimlik}", data={"islem": islem, **veri}, follow_redirects=True).text


# --- Denetçi: yanlış yeri gösterir ve düzeltir ---

@pytest.mark.parametrize(("metin", "duzgun"), [
    ("Bahçelievler'de 4 + 1 daire.", "Bahçelievler'de 3+1 daire."),
    ("Bahçelievler, 5. katta.", "Bahçelievler, 4. katta."),
    ("Bahçelievler, on katlı binada.", "Bahçelievler, 8 katlı binada."),
    ("Bahçelievler, 140 m².", "Bahçelievler, 125 m²."),
    ("Bahçelievler, 15,5 milyon TL.", "Bahçelievler, 14.500.000 TL."),
    ("Bahçelievler, METRO 3 dakika.", "Bahçelievler, METRO 7 dakika."),
    ("Bahçelievler'de kiralık.", "Bahçelievler'de satılık."),
    ("Bahçelievler'de daire. Son fırsat! Asansörlü.", "Bahçelievler'de daire. Asansörlü."),
])
def test_tek_tusla_duzelir(metin, duzgun):
    sorun, = denetle(metin, EV)
    assert sorun.parca in metin
    assert duzelt(metin, sorun) == duzgun and denetle(duzgun, EV) == []


@pytest.mark.parametrize("metin", [
    "Bahçelievler Havuzbaşı Mahallesinde 3+1.",  # yer adı özellik sanılmaz
    "Bahçelievler, net 110 m², aidat 2.500 TL.", "Bahçelievler, 14,5 milyon TL.", "Bahçelievler, mutfak yenilendi.",
])
def test_dogru_bilgi_yanlis_sayilmaz(metin):
    assert denetle(metin, EV) == []


def test_veride_olmayan_bilgi_kendiliginden_duzelmez():
    sorun, = denetle("Bahçelievler'de saunalı daire.", EV)
    assert sorun.duzgun is None and sorun.parca == "sauna" and duzelt("x sauna", sorun) == "x sauna"


def test_isaretler_metni_bozmaz():
    metin = "Bahçelievler'de 4+1, 5. katta, saunalı. Son fırsat!"
    parcalar = isaretli(metin, denetle(metin, EV))
    assert "".join(p for p, _ in parcalar) == metin
    assert [p for p, s in parcalar if s] == ["4+1", "5. kat", "sauna", "Son fırsat!"]


# --- Excel ---

def test_form_ve_excel_ayni_evi_verir():
    assert ev_cevir(form_degerleri(EV))[0] == EV


@pytest.mark.parametrize(("degisen", "hata"), [
    ({"no": ""}, "boş olamaz"), ({"fiyat": "pahalı"}, "Fiyat sayı olmalı"), ({"oda": "üç"}, "3+1 gibi"),
    ({"islem": "takas"}, "satılık ya da kiralık"), ({"yakin": "metro"}, "metro 7"),
    ({"yakin": "stadyum 5"}, "Bilinen yerler"),
    ({"kat": "9", "bina_kat": "5"}, "büyük"), ({"m2": "0"}, "sıfırdan büyük"),
])
def test_yanlis_satir_nedeniyle_reddedilir(degisen, hata):
    with pytest.raises(SatirHatasi, match=re.escape(hata)):
        ev_cevir({**SATIR, **degisen})


def test_farkli_yazimlar_okunur():
    ev, uyarilar = ev_cevir({**SATIR, "kat": "Zemin", "bina_kat": 5.0, "oda": "2,5 + 1", "mahalle": "Moda Mah.",
                             "ozellikler": "Asansörlü, kapalı garaj, kuzine", "yakin": "metro: 7 dk; sahil 12"})
    assert (ev.kat, ev.bina_kat, ev.oda, ev.mahalle, ev.fiyat) == (0, 5, "2.5+1", "Moda", 14_500_000)
    assert ev.ozellikler == ["asansor", "otopark"] and ev.yakin == {"metro": 7, "sahil": 12}
    assert ev.notlar == "kuzine" and "kuzine" in uyarilar[0]  # tanınmayan özellik kaybolmaz


def test_dosyadaki_hatali_satir_digerlerini_engellemez():
    csv = "İlan No;İlçe;Brüt m²;Fiyat (TL)\nA;Kadıköy;100;5.000.000\nB;;100;1\nA;Şile;1;1\n".encode("cp1254")
    s = oku("evler.csv", csv)
    assert [e.ilce for e in s.evler] == ["Kadıköy"]
    assert "Satır 3" in s.hatalar[0] and "iki kez" in s.hatalar[1]
    for ad, icerik in (("a.txt", b""), ("a.xlsx", b"bozuk"), ("a.csv", b"a;b\n")):
        with pytest.raises(SatirHatasi):
            oku(ad, icerik)


def test_esittir_ile_baslayan_metin_formul_olmaz():
    assert load_workbook(io.BytesIO(excel_yaz([["=1+1"]]))).active.cell(2, 1).data_type != "f"


def test_her_ozellik_kendi_adindan_taninir():
    for kod, (ad, _) in OZELLIK.items():
        assert ev_cevir({**SATIR, "ozellikler": ad})[0].ozellikler == [kod], ad


# --- Program ---

def test_kurulmadan_hicbir_sayfa_acilmaz(tmp_path):
    c = uygulama(tmp_path, KOD)[0].test_client()
    for yol in ("/", "/evler", "/onayli-ilanlar.xlsx", "/yedek.db"):
        assert c.get(yol).headers["Location"] == "/kurulum"


def test_calisan_yonetime_giremez_baska_site_form_gonderemez(kurulu):
    app, yonetici = kurulu
    yonetici.post("/yonetim/kullanici", data={"ad": "Deniz", "parola": PAROLA, "rol": "calisan"})
    c = app.test_client()
    c.post("/giris", data={"ad": "Deniz", "parola": PAROLA})
    assert c.get("/").status_code == 200 and c.get("/yonetim").status_code == 403
    assert c.post("/toplu-yaz", headers={"Origin": "https://baska.example"}).status_code == 403


def test_excelden_onaya(kurulu):
    c = kurulu[1]
    assert "Evlerini yükle" in c.get("/").text
    satir = ["A-1", "kiralık", "Kadıköy", "Moda", "daire", "2+1", 90, 75, 3, 5, 10, 45000, 1500, "asansör", "metro 5"]
    r = c.post("/yukle", data={"dosya": (io.BytesIO(excel(list(SUTUNLAR), satir)), "e.xlsx")})
    assert "1 ev alındı" in r.text
    assert "1 evin ilanı yazılmadı" in c.get("/").text
    c.post("/toplu-yaz")
    assert "İlan onayını bekliyor" in c.get("/").text and "KİRALIK" in c.get("/ev/1").text
    assert "Önce metni oku" in yolla(c, 1, "onayla")
    assert "Avdy onayladı" in yolla(c, 1, "onayla", okudum="on")
    assert "Bütün ilanlar hazır" in c.get("/").text
    disari = load_workbook(io.BytesIO(c.get("/onayli-ilanlar.xlsx").data)).active
    assert disari.cell(2, 17).value.startswith("Kadıköy Moda")

    satir[11] = 40000  # kira düştü: onay kendiliğinden kalkar, tek tuşla düzelir
    c.post("/yukle", data={"dosya": (io.BytesIO(excel(list(SUTUNLAR), satir)), "e.xlsx")})
    assert "Yayındaki ilan artık yanlış" in c.get("/").text
    assert "40.000 TL" in yolla(c, 1, "duzelt", sira="0") and "Onaylanamaz" not in yolla(c, 1, "onayla", okudum="on")


def test_yanlis_metin_onaylanmaz(demo):
    assert "Onaylanamaz: Oda sayısı" in yolla(demo, 1, "onayla", okudum="on")
    sayfa = yolla(demo, 1, "duzelt")
    assert "Veride olmayan özellik: havuz" in sayfa and "3+1</mark>" not in sayfa and "baskı dili</b>" not in sayfa


def test_demo_sayfalari(demo):
    for yol in ("/", "/evler", "/evler?durum=onayli", "/evler?ara=kadıköy", "/evler?arsiv=1", "/ev/1",
                "/ev/1/duzenle", "/ev/yeni", "/yukle", "/sablon.xlsx", "/yonetim", "/hesabim"):
        assert demo.get(yol).status_code == 200, yol
    assert demo.get("/ev/999").status_code == 404
    yolla(demo, 1, "arsivle")
    assert "Kadıköy" not in demo.get("/evler").text and "Kadıköy" in demo.get("/evler?arsiv=1").text


def test_elle_eklenen_ev(kurulu):
    c = kurulu[1]
    assert "sayı olmalı" in c.post("/ev/yeni", data={**SATIR, "fiyat": "x"}).text
    assert "Bu evin ilanı yazılmadı" in c.post("/ev/yeni", data=SATIR, follow_redirects=True).text
    assert "zaten var" in c.post("/ev/yeni", data=SATIR).text


def test_arama_buyuk_i_harfini_bulur(kurulu):
    c = kurulu[1]
    c.post("/ev/yeni", data={**SATIR, "ilce": "İzmit"})
    assert all("İzmit" in c.get(f"/evler?ara={a}").text for a in ("izmit", "İZMİT"))
    assert "İzmit" not in c.get("/evler?ara=ankara").text
