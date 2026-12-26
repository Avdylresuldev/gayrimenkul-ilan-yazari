from types import SimpleNamespace as N

import pytest

from degerlendir import denetci_olc, isaret_testi
from ilan_yazari import ClaudeYazari, Ev, SablonYazari, denetle, hazirla, portfoy
from ilan_yazari.web import uygulama

EV = Ev("T-1", "Kadıköy", "daire", "3+1", 125, 4, 8, 6, 14_500_000, ["asansor", "balkon"], {"metro": 7})


@pytest.mark.parametrize("ev", portfoy(), ids=lambda e: e.no)
def test_sablon_metni_temizdir(ev):
    assert denetle(SablonYazari().yaz(ev), ev) == []


@pytest.mark.parametrize(("metin", "beklenen"), [
    ("Kadıköy'de 4+1 daire.", "Oda sayısı"),
    ("Kadıköy'de 130 m² daire.", "Alan"),
    ("Kadıköy'de 5. katta daire.", "Kat 5"),
    ("Kadıköy'de on katlı binada.", "katlı"),
    ("Kadıköy'de sıfır daire.", "Sıfır"),
    ("Kadıköy'de 15.000.000 TL.", "Fiyat"),
    ("Kadıköy'de havuzlu site.", "havuz"),
    ("Kadıköy'de, asansör yok.", "yok denmiş: asansör"),
    ("Kadıköy'de metro 3 dakika.", "doğrusu 7"),
    ("Kadıköy'de okul 3 dakika.", "veride bu bilgi yok"),
    ("Kadıköy'de garantili getiri.", "kazanç garantisi"),
    ("Kadıköy'de, 0532 000 00 00", "telefon"),
    ("Güzel bir daire.", "İlçe adı"),
])
def test_hata_yakalanir(metin, beklenen):
    assert any(beklenen in s for s in denetle(metin, EV))


def test_olumsuz_cumle_uydurma_sayilmaz():
    assert denetle("Kadıköy'de 3+1 daire. Binada havuz bulunmuyor.", EV) == []


def test_ayni_metinde_celisen_cumle_yakalanir():
    metin = "Kadıköy'de 3+1 daire. Binada havuz yok. Çatıda havuz keyfi sizi bekliyor."
    assert denetle(metin, EV) == ["Veride olmayan özellik: havuz"]


class SahteClaude:
    def __init__(self, *metinler):
        self.metinler, self.istekler, self.messages = list(metinler), [], self

    def create(self, **istek):
        self.istekler.append(istek)
        return N(stop_reason="end_turn", content=[N(type="text", text=self.metinler.pop(0))])


def test_sorunlu_metin_modele_geri_gider():
    sahte = SahteClaude("Kadıköy'de havuzlu 3+1.", "Kadıköy'de 3+1 daire.")
    ilan = hazirla(EV, ClaudeYazari(istemci=sahte))
    assert ilan.yayinlanabilir and ilan.deneme == 2
    assert "havuz" in sahte.istekler[1]["messages"][-1]["content"]


def test_duzelmeyen_metin_yayinlanmaz():
    ilan = hazirla(EV, ClaudeYazari(istemci=SahteClaude(*["Kadıköy'de havuzlu 3+1."] * 3)))
    assert not ilan.yayinlanabilir and ilan.deneme == 3


def test_denetci_bilinen_hatalari_kacirmaz():
    sonuc, bos_alarm, _ = denetci_olc()
    assert bos_alarm == 0
    assert all(y == n for ad, (y, n) in sonuc.items() if ad != "listede olmayan iddia")


@pytest.mark.parametrize(("a", "b", "p"), [
    ([True] * 5, [True] * 5, 1.0), ([False] * 6, [True] * 6, 0.03125), ([True, False], [False, True], 1.0),
])
def test_isaret_testi(a, b, p):
    assert isaret_testi(a, b) == p


def test_web():
    c = uygulama().test_client()
    assert "uyumlu" in c.get("/?ev=PRT-303").text
    yanit = c.post("/", data={"ev": "PRT-301", "islem": "denetle", "metin": "Kadıköy'de havuzlu 3+1"})
    assert "Yayınlanamaz" in yanit.text
    assert c.get("/?ev=yok").status_code == 404
