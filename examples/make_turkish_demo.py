"""Invented demonstration data: no real places, people or measurements.

Deterministic (fixed seed, standard library only). Writes ``demo_turkiye_ornek.csv`` in the
current folder.
"""

import csv
import random

rng = random.Random(20261202)
regions = {
    "Ege Kıyısı": (31000, 11.2),
    "İç Yayla": (25500, 9.6),
    "Karadeniz Hattı": (24000, 9.9),
    "Güney Ovası": (27500, 10.1),
}
names = [
    "Örnekköy",
    "Şahinova",
    "Çınaraltı",
    "Gümüşdere",
    "Ağaçlı",
    "Işıklar",
    "Üçpınar",
    "Bahçelievler Mah.",
    "Dörtyol Yeni",
    "Kuzeyyaka",
]
rows = []
for i in range(60):
    region, (inc, edu) = list(regions.items())[i % 4]
    edu_y = round(edu + rng.gauss(0, 1.1), 1)
    income = round(inc + (edu_y - edu) * 1700 + rng.gauss(0, 2200))
    unemployment = round(max(2.0, 11.5 - (edu_y - 8) * 0.55 + rng.gauss(0, 1.3)), 1)
    rows.append(
        {
            "şehir": f"{names[i % len(names)]} {i // len(names) + 1}",
            "bölge": region,
            "gelir": income,
            "eğitim_yılı": edu_y,
            "işsizlik_oranı": unemployment,
        }
    )
for r in rng.sample(rows, 4):  # a few missing values on purpose
    r["gelir"] = ""
with open("demo_turkiye_ornek.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
