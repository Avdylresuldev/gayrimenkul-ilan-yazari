"""Web arayüzü. Başlatmak için: python -m ilan_yazari"""

from __future__ import annotations

import os
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

from flask import Flask, Response, flash, g, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException, NotFound

from .aktar import ORNEK_SATIR, SUTUNLAR, SatirHatasi, ev_cevir, excel, form_degerleri, oku
from .denetci import OZELLIK_ADI, YERLER, isaretli
from .depo import Depo, DepoHatasi
from .hesap import giris_kur, yonetici_ister
from .rehber import isler
from .vt import KayitYok, Vt
from .yazar import ClaudeYazari, SablonYazari, YazimHatasi, portfoy

DURUM = {"yok": "Yazılmadı", "taslak": "Onay bekliyor", "onayli": "Onaylı", "eskidi": "Bilgi değişti"}
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TOPLU = 10  # Claude ile tek istekte en çok bu kadar ilan yazılır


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


def uygulama(klasor: Path, kurulum_kodu: str = "", demo: bool = False, yazar: Any = None) -> tuple[Flask, Vt]:
    app = Flask(__name__)
    vt = Vt(klasor / "ilan.db", "")
    giris_kur(app, vt, klasor, kurulum_kodu, demo)
    depo = Depo(vt)

    def anahtar() -> str:
        return vt.ayar("claude_anahtari") or os.environ.get("ANTHROPIC_API_KEY", "")

    def yazici() -> Any:
        return yazar or (ClaudeYazari(anahtar=anahtar()) if anahtar() else SablonYazari())

    app.jinja_env.globals.update(OZELLIK=OZELLIK_ADI, DURUM=DURUM, SUTUN=SUTUNLAR, YERLER=YERLER)
    app.jinja_env.filters["tl"] = lambda t: f"{t:,} TL".replace(",", ".")

    def ornek_yukle(kim: str) -> None:
        for ev in portfoy():
            depo.kaydet(ev, kim)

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
        return render_template("bugun.html", isler=isler(evler), toplam=len(evler),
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
