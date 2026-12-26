"""python -m ilan_yazari          kendi verinle kur ve çalıştır
python -m ilan_yazari --demo   girişsiz, örnek veriyle dene
"""

from ilan_yazari.calistir import baslat
from ilan_yazari.web import uygulama

if __name__ == "__main__":
    baslat("Emlak Asistanı", 5003, uygulama)
