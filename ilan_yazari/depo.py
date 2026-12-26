"""Portföyü ve ilan metinlerini saklar.

İlanın durumu:  yok       henüz yazılmadı
                taslak    yazıldı, onay bekliyor
                onayli    bir kişi okuyup onayladı, yayına hazır
                eskidi    onaydan sonra ev bilgisi değişti, metin artık tutmuyor
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from typing import Any

from .denetci import Ev, denetle, duzelt, kucult
from .musteri import Istek, eslestir
from .vt import KayitYok, Vt
from .yazar import ISTEMLER, Yazar, hazirla

SEMA = """
CREATE TABLE IF NOT EXISTS ev (
  id INTEGER PRIMARY KEY, no TEXT UNIQUE, veri TEXT, arsiv INTEGER DEFAULT 0,
  metin TEXT DEFAULT '', durum TEXT DEFAULT 'yok', onaylayan TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS gecmis (
  id INTEGER PRIMARY KEY, ev_id INTEGER REFERENCES ev(id), zaman TEXT, kim TEXT, olay TEXT);
CREATE TABLE IF NOT EXISTS mesaj (
  id INTEGER PRIMARY KEY, zaman TEXT, kimden TEXT, metin TEXT, istek TEXT, yerler TEXT, cevaplayan TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS komut (ad TEXT PRIMARY KEY, metin TEXT, ekleyen TEXT, zaman TEXT);
CREATE TABLE IF NOT EXISTS olcum (
  id INTEGER PRIMARY KEY, komut TEXT, temiz INTEGER, toplam INTEGER, zaman TEXT, sorunlar TEXT);
CREATE TABLE IF NOT EXISTS ofis_belgesi (ad TEXT PRIMARY KEY, metin TEXT, ekleyen TEXT, zaman TEXT);
"""


class DepoHatasi(ValueError):
    pass


class Depo:
    def __init__(self, vt: Vt):
        self.vt = vt
        self.vt.db.executescript(SEMA)

    def kaydet(self, ev: Ev, kim: str) -> bool:
        """Evi ekler ya da ilan numarası varsa günceller. Yeni eklendiyse True döndürür."""
        veri = json.dumps(asdict(ev), ensure_ascii=False)
        eski = self.vt.db.execute("SELECT * FROM ev WHERE no = ?", (ev.no,)).fetchone()
        with self.vt.db as db:
            if eski is None:
                kimlik = db.execute("INSERT INTO ev (no, veri) VALUES (?,?)", (ev.no, veri)).lastrowid
                self._gecmis(kimlik, kim, "Ev eklendi")
                return True
            if eski["veri"] != veri:
                db.execute("UPDATE ev SET veri = ? WHERE id = ?", (veri, eski["id"]))
                self._gecmis(eski["id"], kim, "Ev bilgisi değişti")
                if eski["durum"] == "onayli" and denetle(eski["metin"], ev):
                    db.execute("UPDATE ev SET durum = 'eskidi', onaylayan = '' WHERE id = ?", (eski["id"],))
                    self._gecmis(eski["id"], "program", "Onay kalktı: metin yeni bilgiyle uyuşmuyor")
        return False

    def getir(self, kimlik: int) -> dict[str, Any]:
        r = self.vt.db.execute("SELECT * FROM ev WHERE id = ?", (kimlik,)).fetchone()
        if r is None:
            raise KayitYok(kimlik)
        return _satir(r)

    def listele(self, durum: str = "", ara: str = "", arsiv: bool = False) -> list[dict[str, Any]]:
        satirlar = map(_satir, self.vt.db.execute("SELECT * FROM ev WHERE arsiv = ? ORDER BY id DESC", (int(arsiv),)))
        ara = kucult(ara.strip())
        return [s for s in satirlar if (not durum or s["durum"] == durum)
                and (not ara or ara in kucult(f"{s['no']} {s['ev'].ilce} {s['ev'].mahalle} {s['ev'].oda}"))]

    def sayac(self) -> dict[str, int]:
        return {r["durum"]: r["n"] for r in self.vt.db.execute(
            "SELECT durum, COUNT(*) n FROM ev WHERE arsiv = 0 GROUP BY durum")}

    def yaz(self, kimlik: int, yazar: Yazar, kim: str) -> None:
        self.taslak(kimlik, hazirla(self.getir(kimlik)["ev"], yazar).metin, kim, "Metin yazdırıldı")

    def taslak(self, kimlik: int, metin: str, kim: str, olay: str = "Metin elle değiştirildi") -> None:
        if self.getir(kimlik)["metin"] == metin.strip():
            return
        with self.vt.db as db:
            db.execute("UPDATE ev SET metin = ?, durum = 'taslak', onaylayan = '' WHERE id = ?",
                       (metin.strip(), kimlik))
            self._gecmis(kimlik, kim, olay)

    def duzelt(self, kimlik: int, sira: int | None, kim: str) -> None:
        """Bir sorunu ya da (sira=None) programın düzeltebildiği hepsini düzeltir."""
        s = self.getir(kimlik)
        sorunlar = s["sorunlar"] if sira is None else s["sorunlar"][sira:sira + 1]
        metin = s["metin"]
        for x in sorunlar:
            metin = duzelt(metin, x)
        self.taslak(kimlik, metin, kim, "Düzeltildi: " + "; ".join(x.mesaj for x in sorunlar if x.duzgun is not None))

    def onayla(self, kimlik: int, kim: str) -> None:
        s = self.getir(kimlik)
        if not s["metin"]:
            raise DepoHatasi("Önce ilan metni yazılmalı")
        if sorunlar := denetle(s["metin"], s["ev"]):
            raise DepoHatasi("Onaylanamaz: " + "; ".join(map(str, sorunlar)))
        with self.vt.db as db:
            db.execute("UPDATE ev SET durum = 'onayli', onaylayan = ? WHERE id = ?", (kim, kimlik))
            self._gecmis(kimlik, kim, "İlan onaylandı")

    def arsivle(self, kimlik: int, kim: str, geri: bool = False) -> None:
        self.getir(kimlik)
        with self.vt.db as db:
            db.execute("UPDATE ev SET arsiv = ? WHERE id = ?", (int(not geri), kimlik))
            self._gecmis(kimlik, kim, "Arşivden çıkarıldı" if geri else "Arşive kaldırıldı")

    def gecmis(self, kimlik: int) -> list[Any]:
        return self.vt.db.execute("SELECT * FROM gecmis WHERE ev_id = ? ORDER BY id DESC", (kimlik,)).fetchall()

    def _gecmis(self, kimlik: int | None, kim: str, olay: str) -> None:
        self.vt.db.execute("INSERT INTO gecmis (ev_id, zaman, kim, olay) VALUES (?,?,?,?)",
                           (kimlik, simdi(), kim, olay))

    # --- Müşteri mesajları ---

    def mesaj_ekle(self, kimden: str, metin: str, istek: Istek, yerler: list[tuple[int, int]]) -> int:
        if not metin.strip():
            raise DepoHatasi("Mesaj boş")
        with self.vt.db as db:
            deger = (simdi(), kimden.strip() or "Müşteri", metin, istek.model_dump_json(), json.dumps(yerler))
            r = db.execute("INSERT INTO mesaj (zaman, kimden, metin, istek, yerler) VALUES (?,?,?,?,?)", deger)
            return r.lastrowid or 0

    def mesajlar(self, acik: bool = True) -> list[dict[str, Any]]:
        sonuc = []
        evler = [s["ev"] for s in self.listele()]
        for r in self.vt.db.execute("SELECT * FROM mesaj WHERE (cevaplayan = '') = ? ORDER BY id", (acik,)):
            istek = Istek.model_validate_json(r["istek"])
            sonuc.append({**dict(r), "istek": istek, "yerler": json.loads(r["yerler"]),
                          "uyumlar": eslestir(istek, evler) if istek.niyet in ("arama", "randevu") else []})
        return sonuc

    def mesaj_kapat(self, kimlik: int, kim: str) -> None:
        with self.vt.db as db:
            if not db.execute("UPDATE mesaj SET cevaplayan = ? WHERE id = ?", (kim, kimlik)).rowcount:
                raise KayitYok(kimlik)

    # --- Komutlar: ilanı yazdıran metinler ve ölçümleri ---

    def komutlar(self) -> dict[str, str]:
        hazir = {y.stem: y.read_text(encoding="utf-8") for y in sorted(ISTEMLER.glob("v*.md"))}
        return hazir | {r["ad"]: r["metin"] for r in self.vt.db.execute("SELECT * FROM komut ORDER BY rowid")}

    def komut_ekle(self, metin: str, kim: str) -> str:
        if len(metin.split()) < 10:
            raise DepoHatasi("Komut çok kısa. Ne yazılacağını ve neyin yasak olduğunu anlat")
        ad = f"v{len(self.komutlar()) + 1}"
        with self.vt.db as db:
            db.execute("INSERT INTO komut VALUES (?,?,?,?)", (ad, metin.strip(), kim, simdi()))
        return ad

    def olcum_yaz(self, komut: str, sonuc: list[list[str]]) -> None:
        """sonuc: her ilanda bulunan sorunlar. Boş liste temiz ilandır."""
        with self.vt.db as db:
            db.execute("INSERT INTO olcum (komut, temiz, toplam, zaman, sorunlar) VALUES (?,?,?,?,?)", (
                komut, sum(not x for x in sonuc), len(sonuc), simdi(),
                json.dumps([m for x in sonuc for m in x][:6], ensure_ascii=False)))

    def olcumler(self) -> dict[str, dict[str, Any]]:
        """Her komutun en son ölçümü."""
        return {r["komut"]: {**dict(r), "sorunlar": json.loads(r["sorunlar"])}
                for r in self.vt.db.execute("SELECT * FROM olcum ORDER BY id")}

    # --- Ofis belgeleri ---

    def belge_ekle(self, ad: str, metin: str, kim: str) -> None:
        if not metin.strip():
            raise DepoHatasi(f"{ad} boş")
        with self.vt.db as db:
            db.execute("INSERT OR REPLACE INTO ofis_belgesi VALUES (?,?,?,?)", (ad, metin, kim, simdi()))

    def belge_sil(self, ad: str) -> None:
        with self.vt.db as db:
            db.execute("DELETE FROM ofis_belgesi WHERE ad = ?", (ad,))

    def belgeler(self) -> list[Any]:
        return self.vt.db.execute("SELECT * FROM ofis_belgesi ORDER BY ad").fetchall()


def simdi() -> str:
    return datetime.now().strftime("%d.%m.%Y %H:%M")


def _satir(r: Any) -> dict[str, Any]:
    ev = Ev(**json.loads(r["veri"]))
    return {**dict(r), "ev": ev, "sorunlar": denetle(r["metin"], ev) if r["metin"] else []}
