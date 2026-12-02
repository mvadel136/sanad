"""Seeded tests for the number checker legal_agent.verify (free, instant). Each case: (answer, extracts, must the check pass?).
The checker must catch invented numbers and act numbers, and must not raise false alarms on numbers that are in the extracts.
Usage: uv run -q --with boto3 --with numpy --with snowballstemmer python verify_check.py
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from legal_agent import verify

CTX = ("Article 186 : Le congé ne dépassant pas douze jours ouvrables doit être continu. Arrêté n° 10297 du 12 mars 1965. "
       "Loi n° 2015-031 du 10 septembre 2015. Amende de 1 296 000 UM. JO n° 847, 856, 859. Total 128 792 575 100,74.")
CASES = [
    ("Selon l'article 186, une fraction d'au moins douze jours.", True),
    ("L'amende est de 1.296.000 UM (loi 2015-031).", True),
    ("L'arrêté 10297-1965 s'applique.", True),
    ("Voir les JO n° 847, 856 et 859.", True),
    ("L'amende est de 1 500 000 UM.", False),
    ("La loi 2016-031 abroge ce texte.", False),
    ("L'arrêté 0297-1965 s'applique.", False),
    ("Le total est de 128 792 975 100,74.", False),
]


def main():
    ok = 0
    for ans, want in CASES:
        got = verify(ans, CTX)["ok"]
        ok += got == want
        print("OK  " if got == want else "FAIL", want, got, ans)
    print(f"seeded checks: {ok}/{len(CASES)}")
    sys.exit(0 if ok == len(CASES) else 1)


if __name__ == "__main__":
    main()
