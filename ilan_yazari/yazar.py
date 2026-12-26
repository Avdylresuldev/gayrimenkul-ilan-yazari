"""İlan metni üretir, denetler ve hata varsa modele geri gönderir."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

from .denetci import OZELLIK_ADI, Ev, Sorun, bas_harf, denetle

VARSAYILAN_MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5")
ISTEMLER = Path(__file__).parent / "istemler"


class YazimHatasi(RuntimeError):
    pass


class Yazar(Protocol):
    def yaz(self, ev: Ev, onceki: str | None = None, sorunlar: list[Any] | None = None) -> str: ...


class SablonYazari:
    """Modelsiz çalışan basit şablon. Doğrudur ama tekdüzedir; kıyas noktası olarak durur."""

    def yaz(self, ev: Ev, onceki: str | None = None, sorunlar: list[Any] | None = None) -> str:
        yer = f"{ev.ilce} {ev.mahalle} Mahallesinde" if ev.mahalle else f"{ev.ilce} bölgesinde"
        c = [f"{yer} {ev.islem} {ev.m2} m²{', ' + ev.oda if ev.oda else ''} {ev.tur}."]
        if ev.bina_kat:  # arsa gibi binası olmayan ilanda bu cümle yazılmaz
            yas = "Yeni binada" if ev.bina_yasi == 0 else f"{ev.bina_yasi} yıllık binada"
            kat = {0: "zemin", -1: "bodrum"}.get(ev.kat, f"{ev.kat}.")
            c.append(f"{yas}, {ev.bina_kat} katlı yapının {kat} katında.")
        if ev.ozellikler:
            c.append("Öne çıkanlar: " + ", ".join(OZELLIK_ADI[o] for o in ev.ozellikler) + ".")
        c += [f"{bas_harf(yer)} {dk} dakika." for yer, dk in ev.yakin.items()]
        if ev.notlar:
            c.append(ev.notlar.strip().rstrip(".") + ".")
        fiyat = "Aylık kira" if ev.islem == "kiralık" else "Fiyat"
        return " ".join([*c, f"{fiyat} {ev.fiyat:,} TL.".replace(",", ".")])


class ClaudeYazari:
    def __init__(self, istem: str = "v3", istemci: Any = None, model: str = VARSAYILAN_MODEL,
                 anahtar: str = "", metin: str = ""):
        """metin verilirse dosyadaki komut yerine o kullanılır."""
        if istemci is None:
            import anthropic  # yalnızca gerçek model kullanılacaksa gerekir

            istemci = anthropic.Anthropic(api_key=anahtar or None)
            self.api_hatasi: tuple[type[Exception], ...] = (anthropic.APIError,)
        else:
            self.api_hatasi = ()
        self.istemci, self.model = istemci, model
        self.sistem = metin or (ISTEMLER / f"{istem}.md").read_text(encoding="utf-8")

    def yaz(self, ev: Ev, onceki: str | None = None, sorunlar: list[Any] | None = None) -> str:
        veri = json.dumps(asdict(ev), ensure_ascii=False, indent=1)
        mesajlar: list[dict[str, Any]] = [{"role": "user", "content": f"<ev>\n{veri}\n</ev>"}]
        if onceki and sorunlar:
            mesajlar += [{"role": "assistant", "content": onceki},
                         {"role": "user", "content": "Denetim şu sorunları buldu, düzeltip metni baştan yaz:\n- "
                                                     + "\n- ".join(map(str, sorunlar))}]
        try:
            yanit = self.istemci.messages.create(model=self.model, max_tokens=800, system=self.sistem,
                                                 messages=mesajlar)
        except self.api_hatasi as e:
            raise YazimHatasi(f"Claude'a ulaşılamadı: {e}") from e
        metin = "".join(b.text for b in yanit.content if b.type == "text").strip()
        if yanit.stop_reason != "end_turn" or not metin:
            raise YazimHatasi(f"Metin tamamlanmadı: {yanit.stop_reason}")
        return metin


@dataclass(frozen=True)
class Ilan:
    metin: str
    sorunlar: list[Sorun]
    deneme: int

    @property
    def yayinlanabilir(self) -> bool:
        return not self.sorunlar


def hazirla(ev: Ev, yazar: Yazar, azami: int = 3) -> Ilan:
    """Temiz metin çıkana ya da deneme hakkı bitene kadar yazdırır. Sorunlu metin yayına gitmez."""
    metin = yazar.yaz(ev)
    sorunlar, deneme = denetle(metin, ev), 1
    while sorunlar and deneme < azami:
        metin = yazar.yaz(ev, metin, sorunlar)
        sorunlar, deneme = denetle(metin, ev), deneme + 1
    return Ilan(metin, sorunlar, deneme)


def portfoy(yol: Path = Path(__file__).parent.parent / "veri" / "portfoy.json") -> list[Ev]:
    return [Ev(**e) for e in json.loads(yol.read_text(encoding="utf-8"))]
