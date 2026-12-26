"""Portföy ekranı: python -m ilan_yazari.web   http://127.0.0.1:5003"""

from __future__ import annotations

import os

from flask import Flask, abort, render_template, request

from .denetci import OZELLIK_ADI, denetle
from .yazar import ClaudeYazari, SablonYazari, hazirla, portfoy


def uygulama() -> Flask:
    app = Flask(__name__)
    evler = {e.no: e for e in portfoy()}
    claude = bool(os.environ.get("ANTHROPIC_API_KEY"))
    yazar = ClaudeYazari() if claude else SablonYazari()
    app.jinja_env.globals.update(OZELLIK=OZELLIK_ADI, yontem="Claude" if claude else "şablon")
    app.jinja_env.filters["tl"] = lambda t: f"{t:,} TL".replace(",", ".")

    @app.route("/", methods=["GET", "POST"])
    def ekran() -> str:
        ev = evler.get(request.values.get("ev", next(iter(evler))))
        if ev is None:
            abort(404)
        if request.method == "POST" and request.form.get("islem") == "denetle":
            metin = request.form.get("metin", "")
        else:
            metin = hazirla(ev, yazar).metin
        return render_template("ekran.html", evler=evler.values(), ev=ev, metin=metin, sorunlar=denetle(metin, ev))

    return app


if __name__ == "__main__":
    uygulama().run(port=5003)
