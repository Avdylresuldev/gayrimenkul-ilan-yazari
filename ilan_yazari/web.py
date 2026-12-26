"""Web arayüzü. Başlatmak için: python -m ilan_yazari"""

from __future__ import annotations

import io
import json
import os
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

from flask import Flask, Response, flash, g, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException, NotFound

from . import cevap as soru_cevap
from .aktar import ORNEK_SATIR, SUTUNLAR, SatirHatasi, ev_cevir, excel, form_degerleri, oku
from .arama import Arama, bol
from .denetci import OZELLIK_ADI, YERLER, denetle, isaretli
from .depo import Depo, DepoHatasi
from .hesap import giris_kur, yonetici_ister
from .musteri import NIYET, ClaudeAnlayici, Istek, cevap, kurallarla_anla
from .rehber import isler, mesaj_isleri
from .vt import KayitYok, Vt
from .yazar import ClaudeYazari, SablonYazari, YazimHatasi, portfoy

DURUM = {"yok": "Yazılmadı", "taslak": "Onay bekliyor", "onayli": "Onaylı", "eskidi": "Bilgi değişti"}
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TOPLU = 10  # Claude ile tek istekte en çok bu kadar ilan yazılır
VERI = Path(__file__).parent.parent / "veri"


def _demo_durumu(depo: Depo) -> None:
    """Demoda her durumdan bir örnek görünsün. Yanlışlar bilerek konur."""
    evler = {e["no"]: e for e in depo.listele()}
    for no in ("PRT-301", "PRT-302", "PRT-303", "PRT-304"):
        depo.yaz(evler[no]["id"], SablonYazari(), "demo")
    depo.taslak(evler["PRT-301"]["id"], (
        "Kadıköy'de satılık 125 m², 4+1 daire. 6 yıllık binada, 5. katta. Asansörlü, otoparklı ve balkonlu. "
        "Yaz akşamlarında ortak havuz sizi bekliyor. Metro 3 dakika. Son fırsat, acele edin! Fiyat 14.500.000 TL."),
        "demo")
    depo.onayla(evler["PRT-302"]["id"], "demo")
    ev = depo.getir(evler["PRT-303"]["id"])["ev"]
    depo.onayla(evler["PRT-303"]["id"], "demo")
    depo.kaydet(replace(ev, fiyat=ev.fiyat - 400_000), "demo")  # fiyat düştü, onaylı ilan eskidi


def _boya(metin: str, yerler: list[tuple[int, int]]) -> list[tuple[str, bool]]:
    """Metni (parça, anlaşıldı mı) listesine böler. Üst üste binen yerler birleşir."""
    sonuc, son = [], 0
    for a, b in yerler:
        if b <= son:
            continue
        a = max(a, son)
        sonuc += [(metin[son:a], False), (metin[a:b], True)]
        son = b
    return [p for p in [*sonuc, (metin[son:], False)] if p[0]]


def uygulama(klasor: Path, kurulum_kodu: str = "", demo: bool = False, yazar: Any = None) -> tuple[Flask, Vt]:
    app = Flask(__name__)
    vt = Vt(klasor / "ilan.db", "")
    giris_kur(app, vt, klasor, kurulum_kodu, demo)
    depo = Depo(vt)

    def anahtar() -> str:
        return vt.ayar("claude_anahtari") or os.environ.get("ANTHROPIC_API_KEY", "")

    def yazici(komut: str = "") -> Any:
        ad = komut or vt.ayar("komut", "v3")
        return yazar or (ClaudeYazari(ad, anahtar=anahtar(), metin=depo.komutlar().get(ad, "")) if anahtar()
                         else SablonYazari())

    def anla(metin: str) -> tuple[Istek, list[tuple[int, int]]]:
        """Claude varsa isteği o çıkarır. Mesajda işaretlenen yerleri her zaman kurallar bulur."""
        istek, yerler = kurallarla_anla(metin)
        if anahtar():
            try:
                istek = ClaudeAnlayici(anahtar=anahtar()).anla(metin)
            except Exception:  # noqa: BLE001  ağ, kota ve anahtar hatasında kuralların sonucu kullanılır
                flash("Claude'a ulaşılamadı, mesajı hazır kurallar okudu.", "hata")
        return istek, yerler

    app.jinja_env.globals.update(OZELLIK=OZELLIK_ADI, DURUM=DURUM, SUTUN=SUTUNLAR, YERLER=YERLER, NIYET=NIYET)
    app.jinja_env.filters["tl"] = lambda t: f"{t:,} TL".replace(",", ".")

    def ornek_yukle(kim: str) -> None:
        for ev in portfoy():
            depo.kaydet(ev, kim)
        for m in json.loads((VERI / "mesajlar.json").read_text(encoding="utf-8")):
            depo.mesaj_ekle(m["kimden"], m["metin"], *kurallarla_anla(m["metin"]))
        for yol in sorted((VERI / "belgeler").glob("*.md")):
            depo.belge_ekle(yol.stem, yol.read_text(encoding="utf-8"), kim)

    if demo:
        vt.ayar_yaz("kurum", "Örnek Emlak")
        ornek_yukle("demo")
        _demo_durumu(depo)

    @app.context_processor
    def ek() -> dict[str, Any]:
        return {"okuma": "Claude" if anahtar() else "hazır şablon"}

    @app.after_request
    def basliklar(y: Response) -> Response:
        y.headers.setdefault("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "frame-ancestors 'none'; form-action 'self'")
        y.headers["X-Content-Type-Options"] = "nosniff"
        return y

    @app.errorhandler(KayitYok)
    def kayit_yok(_: KayitYok) -> Any:
        return hata(NotFound())

    @app.errorhandler(HTTPException)
    def hata(e: HTTPException) -> Any:
        metin = {403: "Bu işlem için yetkin yok.", 404: "Aradığın kayıt burada yok.",
                 413: "Dosya çok büyük, en çok 5 MB olabilir."}.get(e.code or 500, "Beklenmeyen bir sorun oluştu.")
        return render_template("hata.html", metin=metin), e.code

    def indir(icerik: bytes, ad: str, tur: str = XLSX) -> Response:
        return Response(icerik, mimetype=tur, headers={"Content-Disposition": f"attachment; filename={ad}"})

    @app.get("/")
    def bugun_sayfasi() -> str:
        evler = depo.listele()
        hepsi = sorted([*isler(evler), *mesaj_isleri(depo.mesajlar())], key=lambda i: i.oncelik)
        return render_template("bugun.html", isler=hepsi, toplam=len(evler),
                               onayli=sum(e["durum"] == "onayli" for e in evler))

    @app.get("/evler")
    def liste() -> str:
        durum, ara, arsiv = request.args.get("durum", ""), request.args.get("ara", ""), "arsiv" in request.args
        return render_template("liste.html", evler=depo.listele(durum, ara, arsiv), sayac=depo.sayac(), durum=durum,
                               ara=ara, arsiv=arsiv)

    @app.post("/ornek")
    def ornek() -> Any:
        ornek_yukle(g.kullanici["ad"])
        return redirect("/")

    @app.route("/yukle", methods=["GET", "POST"])
    def yukle() -> Any:
        sonuc, yeni = None, 0
        if request.method == "POST" and (d := request.files.get("dosya")) and d.filename:
            try:
                sonuc = oku(d.filename, d.read())
                yeni = sum(depo.kaydet(e, g.kullanici["ad"]) for e in sonuc.evler)
            except SatirHatasi as e:
                flash(str(e), "hata")
        return render_template("yukle.html", sonuc=sonuc, yeni=yeni)

    @app.get("/sablon.xlsx")
    def sablon() -> Response:
        return indir(excel([ORNEK_SATIR]), "portfoy-sablonu.xlsx")

    @app.get("/onayli-ilanlar.xlsx")
    def disari() -> Response:
        satirlar = [[*(form_degerleri(s["ev"])[a] for a in SUTUNLAR.values()), s["metin"], s["onaylayan"]]
                    for s in depo.listele("onayli")]
        return indir(excel(satirlar, ("İlan metni", "Onaylayan")), "onayli-ilanlar.xlsx")

    @app.route("/ev/yeni", methods=["GET", "POST"], defaults={"kimlik": None})
    @app.route("/ev/<int:kimlik>/duzenle", methods=["GET", "POST"])
    def duzenle(kimlik: int | None) -> Any:
        s = depo.getir(kimlik) if kimlik else None
        degerler = form_degerleri(s["ev"]) if s else {}
        if request.method == "POST":
            degerler = {a: request.form.get(a, "") for a in SUTUNLAR.values()} | ({"no": s["no"]} if s else {})
            try:
                ev, uyarilar = ev_cevir(degerler)
                if not s and vt.db.execute("SELECT 1 FROM ev WHERE no = ?", (ev.no,)).fetchone():
                    raise SatirHatasi(f"{ev.no} numaralı ilan zaten var")
                depo.kaydet(ev, g.kullanici["ad"])
                for u in uyarilar:
                    flash(u, "iyi")
                kimlik = vt.db.execute("SELECT id FROM ev WHERE no = ?", (ev.no,)).fetchone()["id"]
                return redirect(url_for("ev", kimlik=kimlik))
            except SatirHatasi as e:
                flash(str(e), "hata")
        return render_template("duzenle.html", s=s, degerler=degerler)

    @app.route("/ev/<int:kimlik>", methods=["GET", "POST"])
    def ev(kimlik: int) -> Any:
        s, kim, islem = depo.getir(kimlik), g.kullanici["ad"], request.form.get("islem", "")
        if request.method == "GET":
            return render_template("ev.html", s=s, ev=s["ev"], gecmis=depo.gecmis(kimlik), isler=isler([s]),
                                   parcalar=isaretli(s["metin"], s["sorunlar"]))
        try:
            if islem == "yaz":
                depo.yaz(kimlik, yazici(), kim)
            elif islem == "kaydet":
                depo.taslak(kimlik, request.form.get("metin", ""), kim)
            elif islem == "duzelt":
                sira = request.form.get("sira", "")
                depo.duzelt(kimlik, int(sira) if sira.isdigit() else None, kim)
            elif islem == "onayla":
                if "okudum" not in request.form:
                    raise DepoHatasi("Önce metni oku ve kutuyu işaretle")
                depo.onayla(kimlik, kim)
                flash("İlan onaylandı. Metni kopyalayıp ilan sitesine yapıştırabilirsin.", "iyi")
            elif islem in ("arsivle", "geri"):
                depo.arsivle(kimlik, kim, geri=islem == "geri")
        except (DepoHatasi, YazimHatasi) as e:
            flash(str(e), "hata")
        return redirect(url_for("ev", kimlik=kimlik))

    @app.post("/toplu-yaz")
    def toplu() -> Any:
        yazilacak = depo.listele("yok")[-(TOPLU if anahtar() else 500):]
        try:
            for s in yazilacak:
                depo.yaz(s["id"], yazici(), g.kullanici["ad"])
            flash(f"{len(yazilacak)} ilan yazıldı. Şimdi okuyup onayla.", "iyi")
        except YazimHatasi as e:
            flash(str(e), "hata")
        return redirect("/")

    # --- Müşteriler ---

    @app.route("/musteriler", methods=["GET", "POST"])
    def musteriler() -> Any:
        if request.method == "POST":
            metin = request.form.get("metin", "")[:4000]
            try:
                depo.mesaj_ekle(request.form.get("kimden", ""), metin, *anla(metin))
            except DepoHatasi as e:
                flash(str(e), "hata")
            return redirect(url_for("musteriler"))
        evler = [s["ev"] for s in depo.listele()]
        acik = [{**m, "cevap": cevap(m["istek"], evler, vt.ayar("kurum")), "parcalar": _boya(m["metin"], m["yerler"])}
                for m in depo.mesajlar()]
        return render_template("musteriler.html", mesajlar=acik, biten=depo.mesajlar(False),
                               kimlik={s["no"]: s["id"] for s in depo.listele()})

    @app.post("/musteriler/<int:kimlik>/bitti")
    def mesaj_bitti(kimlik: int) -> Any:
        depo.mesaj_kapat(kimlik, g.kullanici["ad"])
        flash("Mesaj kapandı.", "iyi")
        return redirect(url_for("musteriler"))

    # --- Ofise sor ---

    @app.route("/sor", methods=["GET", "POST"])
    def sor() -> Any:
        soru, sonuc = request.form.get("soru", "").strip()[:500], None
        parcalar = [p for b in depo.belgeler() for p in bol(b["metin"], b["ad"])]
        if soru and parcalar:
            yazan = soru_cevap.ClaudeYazari(anahtar=anahtar()) if anahtar() else None
            sonuc = soru_cevap.Asistan(Arama(parcalar), yazan).sor(soru)
        return render_template("sor.html", soru=soru, sonuc=sonuc, belgeler=depo.belgeler())

    @app.post("/sor/belge")
    def belge_yukle() -> Any:
        for d in [d for d in request.files.getlist("dosya") if d.filename]:
            ad, icerik = Path(d.filename or "").stem, d.read()
            try:
                if (d.filename or "").lower().endswith(".pdf"):
                    from pypdf import PdfReader

                    metin = "\n".join(s.extract_text() for s in PdfReader(io.BytesIO(icerik)).pages)
                else:
                    metin = icerik.decode("utf-8-sig")
                depo.belge_ekle(ad, metin, g.kullanici["ad"])
                flash(f"{ad} eklendi.", "iyi")
            except DepoHatasi as e:
                flash(f"{e}. Taranmış PDF okunmaz.", "hata")
            except Exception:  # noqa: BLE001  pypdf bozuk dosyada çok farklı hatalar verir
                flash(f"{ad} okunamadı. PDF, .txt ya da .md dosyası gerekiyor.", "hata")
        return redirect(url_for("sor"))

    @app.post("/sor/belge/sil")
    @yonetici_ister
    def belge_sil() -> Any:
        depo.belge_sil(request.form.get("ad", ""))
        return redirect(url_for("sor"))

    # --- Komutlar ---

    @app.route("/komutlar", methods=["GET", "POST"])
    def komutlar() -> Any:
        if request.method == "GET":
            return render_template("komutlar.html", komutlar=depo.komutlar(), olcum=depo.olcumler(),
                                   secili=vt.ayar("komut", "v3"), hazir={"v1", "v2", "v3"})
        if g.kullanici["rol"] != "yonetici":
            return render_template("hata.html", metin="Komutları yalnızca yönetici değiştirebilir."), 403
        islem, ad = request.form.get("islem", ""), request.form.get("ad", "")
        try:
            if islem == "ekle":
                yeni = depo.komut_ekle(request.form.get("metin", ""), g.kullanici["ad"])
                flash(f"{yeni} eklendi. Seçmeden önce ölç.", "iyi")
            elif ad not in depo.komutlar():
                raise KayitYok(ad)
            elif islem == "sec":
                vt.ayar_yaz("komut", ad)
                flash(f"Bundan sonra ilanları {ad} yazacak.", "iyi")
            elif islem == "olc":
                if not (anahtar() or yazar):
                    raise DepoHatasi("Ölçmek için Yönetim sayfasından Claude anahtarı gir")
                evler = [s["ev"] for s in depo.listele()][:TOPLU]
                depo.olcum_yaz(ad, [[str(x) for x in denetle(yazici(ad).yaz(e), e)] for e in evler])
        except (DepoHatasi, YazimHatasi) as e:
            flash(str(e), "hata")
        return redirect(url_for("komutlar"))

    @app.route("/yonetim", methods=["GET", "POST"])
    @yonetici_ister
    def yonetim() -> Any:
        if request.method == "POST":
            if ad := request.form.get("kurum", "").strip():
                vt.ayar_yaz("kurum", ad)
            if "anahtar" in request.form:
                vt.ayar_yaz("claude_anahtari", request.form["anahtar"].strip())
            flash("Ayarlar kaydedildi.", "iyi")
            return redirect(url_for("yonetim"))
        kullanicilar = vt.db.execute("SELECT * FROM kullanici WHERE aktif = 1 ORDER BY ad").fetchall()
        return render_template("yonetim.html", anahtar=vt.ayar("claude_anahtari"), kullanicilar=kullanicilar,
                               ortamdan=bool(os.environ.get("ANTHROPIC_API_KEY")))

    @app.get("/yedek.db")
    @yonetici_ister
    def yedek() -> Response:
        with tempfile.TemporaryDirectory() as t:
            vt.yedek(Path(t) / "yedek.db")
            return indir((Path(t) / "yedek.db").read_bytes(), "ilan-yedek.db", "application/octet-stream")

    return app, vt
