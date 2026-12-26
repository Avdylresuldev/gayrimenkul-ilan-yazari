"""Çalışan programı dışarıdan dener: kurar, ev ekler, ilan yazdırır, yanlışı düzeltir.

python tests/kurulum_dene.py             ilk kurulum
python tests/kurulum_dene.py --tekrar    yeniden başlatınca kayıtlar duruyor mu?

GitHub Actions bunu temiz Windows, Mac ve Linux makinelerinde çalıştırır. Ek kütüphane istemez.
"""

import http.cookiejar
import os
import sys
import time
import urllib.parse
import urllib.request

ADRES = "http://127.0.0.1:5003"
HESAP = {"ad": "deneme", "parola": "yalnizca-deneme-icin"}
acici = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def iste(yol: str, form: dict | None = None) -> str:
    veri = None if form is None else urllib.parse.urlencode(form).encode()
    with acici.open(ADRES + yol, veri, timeout=60) as y:
        return y.read().decode("utf-8", errors="replace")


def bekle(saniye: int = 240) -> None:
    son = time.monotonic() + saniye
    while time.monotonic() < son:
        try:
            iste("/saglik")
            return
        except OSError:
            time.sleep(1)
    sys.exit("Program açılmadı")


if __name__ == "__main__":
    bekle()
    if "--tekrar" in sys.argv:
        iste("/giris", HESAP)
        assert "deneme onayladı" in iste("/ev/1"), "kayıtlar kaybolmuş"
        sys.exit(print("Yeniden başlatınca kayıtlar duruyor"))
    iste("/kurulum", {**HESAP, "parola2": HESAP["parola"], "kurum": "Deneme Emlak", "kod": os.environ["KURULUM_KODU"]})
    ev = {"no": "A-1", "ilce": "Kadıköy", "oda": "3+1", "m2": "125", "kat": "4", "bina_kat": "8", "fiyat": "14.500.000"}
    assert "yazılmadı" in iste("/ev/yeni", ev), "ev eklenemedi"
    iste("/ev/1", {"islem": "kaydet", "metin": "Kadıköy'de 125 m², 4+1 daire. Fiyat 14.500.000 TL."})
    assert "doğrusu 3+1" in iste("/ev/1"), "yanlış bilgi bulunamadı"
    assert "<mark" not in iste("/ev/1", {"islem": "duzelt"}), "yanlış düzelmedi"
    assert "deneme onayladı" in iste("/ev/1", {"islem": "onayla", "okudum": "on"}), "onaylanamadı"
    print("Kuruldu, yanlış oda sayısını buldu, düzeltti, ilan onaylandı")
