import io
from types import SimpleNamespace

import pytest

from ilan_yazari.arama import Arama, bol
from ilan_yazari.cevap import BULUNAMADI, Asistan
from ilan_yazari.musteri import ClaudeAnlayici, Istek, cevap, eslestir, kurallarla_anla
from ilan_yazari.web import VERI, _boya, uygulama
from ilan_yazari.yazar import portfoy

KOD, PAROLA = "yalnizca-test", "yalnizca-deneme-icin"
EVLER = portfoy()


@pytest.fixture
def demo(tmp_path):
    return uygulama(tmp_path, demo=True)[0].test_client()


@pytest.fixture
def kurulu(tmp_path):
    app, _ = uygulama(tmp_path, KOD)
    c = app.test_client()
    c.post("/kurulum", data={"kurum": "Deneme", "ad": "Avdy", "parola": PAROLA, "parola2": PAROLA, "kod": KOD})
    return app, c


# --- Müşteri mesajı ---


def test_istek_anlasilir_ve_yeri_boyanir():
    metin = "Kadıköy'de 3+1 satılık daire, asansör şart. Bütçe 15 milyon TL."
    i, yerler = kurallarla_anla(metin)
    assert (i.niyet, i.islem, i.ilceler, i.oda, i.butce) == ("arama", "satılık", ["Kadıköy"], "3+1", 15_000_000)
    assert i.ozellikler == ["asansor"]
    parcalar = _boya(metin, yerler)
    assert "".join(p for p, _ in parcalar) == metin
    assert [p for p, a in parcalar if a] == ["Kadıköy", "3+1", "satılık", "asansör", "15 milyon"]


def test_tam_uyan_once_cok_uymayan_hic_gosterilmez():
    i = Istek(niyet="arama", islem="satılık", ilceler=["Kadıköy", "Sarıyer"], oda="3+1", butce=15_000_000)
    u = eslestir(i, EVLER)
    assert [(x.ev.no, x.uymayan) for x in u] == [("PRT-301", []), ("PRT-306", ["bütçeyi 9.500.000 TL aşıyor"])]
    assert eslestir(Istek(niyet="arama"), EVLER) == []  # hiçbir şart yazmayana rastgele ev önerilmez


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        ("PRT-305 ne kadar?", "güncel fiyatı 21.900.000 TL"),
        ("PRT-999 duruyor mu?", "PRT-999 numaralı ilan artık listemizde yok"),
        ("Bir haftadır bekliyorum", "özür dileriz"),
        ("Üsküdar'da kiralık ev arıyorum", "uyan evimiz şu an yok"),
        ("Kadıköy'de 3+1 arıyoruz, 14 milyon", "Bütün isteklerinize uyan evimiz şu an yok"),
    ],
)
def test_hazir_cevap_yalnizca_kayittaki_bilgiyi_soyler(metin, beklenen):
    assert beklenen in cevap(kurallarla_anla(metin)[0], EVLER, "Ofis")


def test_claude_telefonu_gormez_uydurdugu_ozellik_suzulur():
    gelen = {}

    def parse(**k):
        gelen.update(k)
        return SimpleNamespace(
            stop_reason="end_turn", parsed_output=Istek(niyet="uçuş", oda="3 + 1", ozellikler=["havuz", "ufo"])
        )

    i = ClaudeAnlayici(SimpleNamespace(messages=SimpleNamespace(parse=parse))).anla("Ara: 0532 111 22 33")
    assert "0532" not in str(gelen["messages"])
    assert (i.niyet, i.oda, i.ozellikler) == ("diger", "3+1", ["havuz"])


def test_mesaj_sayfasi(kurulu):
    c = kurulu[1]
    c.post("/ornek")
    assert "Müşteri şikâyet ediyor" in c.get("/").text
    c.post("/musteriler", data={"kimden": "Ayşe", "metin": "PRT-304 duruyor mu? <b>"})
    sayfa = c.get("/musteriler").text
    assert "5 mesaj cevap bekliyor" in sayfa and "42.000.000 TL" in sayfa and "&lt;b&gt;" in sayfa
    c.post("/musteriler/1/bitti")
    assert "4 mesaj" in c.get("/musteriler").text and "cevaplayan Avdy" in c.get("/musteriler").text
    assert c.post("/musteriler/99/bitti").status_code == 404
    assert "Mesaj boş" in c.post("/musteriler", data={"metin": " "}, follow_redirects=True).text


# --- Ofise sor ---


def test_cevap_kaynagiyla_gelir_bilinmeyen_uydurulmaz():
    a = Asistan(
        Arama([p for y in (VERI / "belgeler").glob("*.md") for p in bol(y.read_text(encoding="utf-8"), y.stem)])
    )
    c = a.sor("Pazar günü ev gösterebilir miyim?")
    assert "ev sahibi kabul ederse" in c.metin and c.kaynaklar[0].bolum == "Randevu saatleri"
    assert "yüzde 10" in a.sor("Hizmet bedelinde ne kadar indirim yapabilirim?").metin
    assert a.sor("Ofisin otoparkı var mı?").metin == BULUNAMADI


def test_belge_eklenir_kaldirilir(kurulu):
    app, c = kurulu
    assert "Önce ofis belgelerini ekle" in c.get("/sor").text
    dosya = (io.BytesIO("# Tatil\n\n## Bayram\nBayramda ofis kapalıdır.".encode()), "tatil.md")
    assert "tatil eklendi" in c.post("/sor/belge", data={"dosya": dosya}, follow_redirects=True).text
    assert "Bayramda ofis kapalıdır" in c.post("/sor", data={"soru": "Bayramda ofis açık mı?"}).text
    bozuk = c.post("/sor/belge", data={"dosya": (io.BytesIO(b"x"), "a.pdf")}, follow_redirects=True).text
    assert "a okunamadı" in bozuk
    c.post("/sor/belge/sil", data={"ad": "tatil"})
    assert "Önce ofis belgelerini ekle" in c.get("/sor").text


# --- Komutlar ---


def test_komut_eklenir_secilir_calisan_degistiremez(kurulu):
    app, c = kurulu
    assert "çok kısa" in c.post("/komutlar", data={"islem": "ekle", "metin": "yaz"}, follow_redirects=True).text
    c.post(
        "/komutlar",
        data={"islem": "ekle", "metin": "Kısa ve sade bir ilan yaz, olmayan özelliği ekleme, fiyatı en sona koy"},
    )
    assert "ilanları v4 yazacak" in c.post("/komutlar", data={"islem": "sec", "ad": "v4"}, follow_redirects=True).text
    assert "anahtarı gir" in c.post("/komutlar", data={"islem": "olc", "ad": "v4"}, follow_redirects=True).text
    assert c.post("/komutlar", data={"islem": "sec", "ad": "v9"}).status_code == 404
    c.post("/yonetim/kullanici", data={"ad": "Deniz", "parola": PAROLA, "rol": "calisan"})
    calisan = app.test_client()
    calisan.post("/giris", data={"ad": "Deniz", "parola": PAROLA})
    assert calisan.post("/komutlar", data={"islem": "sec", "ad": "v1"}).status_code == 403


def test_komut_olcumu_yanlis_ilani_sayar(tmp_path):
    class Havuzcu:
        def yaz(self, ev, onceki=None, sorunlar=None):
            return f"{ev.ilce}'de {ev.m2} m² daire, havuzlu."

    c = uygulama(tmp_path, demo=True, yazar=Havuzcu())[0].test_client()
    sayfa = c.post("/komutlar", data={"islem": "olc", "ad": "v3"}, follow_redirects=True).text
    assert "1/6" in sayfa and "Veride olmayan özellik: havuz" in sayfa  # yalnızca bir evde gerçekten havuz var


def test_yeni_sayfalar(demo):
    for yol in ("/musteriler", "/sor", "/komutlar"):
        assert demo.get(yol).status_code == 200
