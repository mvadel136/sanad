"""Tests of currency.py: real rows of legal_graph.sqlite (30 Nov 2026, french-numbers-money.md §2) + KNOWN-TRAPS T1 cases. Run: python test_currency.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from currency import era, to_new_um, factor10_era_suspect, note, prompt_rule, conversions, amount_eras

assert era("1965-12-28", "1 000 000 de francs") == ("CFA", True)
assert era("1973-07-02", "1 200 000 francs") == ("CFA", True)
assert era("1968-01-01") == ("CFA", False) and to_new_um(50000, "CFA") == 1000 and to_new_um(5, "CFA") * 10 == 1
assert era("2010-05-01", "200.000 ouguiyas") == ("UM_OLD", False) and to_new_um(200000, "UM_OLD") == 20000
assert era("2017-12-31") == ("UM_OLD", False) and era("2018-07-01") == ("UM_NEW", False)
assert era("2018-07-24", "80.000 000 A- UM") == ("UM_OLD", True)
assert era("2018-03-13", "dix mille (10000) à cent mille (100000) Ouguiyas") == ("UM_AMBIGUOUS", False)
assert era("2018-03-13", "من ألف (1.000) إلى عشرة آلاف (10.000) أوقية جديدة") == ("UM_NEW", True)
assert era("2017-12-27", "1 Ouguiya nouvelle égale à 10 Ouguiya ancienne")[0] == "UM_NEW"
assert to_new_um(100000, "UM_AMBIGUOUS") is None
assert era("1976-07-12", "59 535 081,64 francs français")[0] == "FOREIGN"
assert era("1991-03-19", "10.000 F. CFA")[0] == "FOREIGN"
assert era("1995-05-02", "dans un délai de huit jours francs")[0] == "UM_OLD"
assert era("1965-01-01", "un délai franc de trois jours")[0] == "CFA" and era("1965-01-01", "un délai franc")[1] is False
assert era("1971-12-29", "15 000 UM par mois") == ("UM_OLD", False)
assert era(None, "70.000 MRU") == ("UM_NEW", True) and era(None, "470 374,40 ouguiya") == (None, False)
assert factor10_era_suspect(500, 50, "2018-06-11") and not factor10_era_suspect(2000000, 200000, "1993-07-20")
cv = conversions("Article 12 : est puni d'une amende de 200.000 à 1.000.000 ouguiyas.")
assert {"20000", "100000", "40000", "4000"} <= cv and "30000" not in cv
assert "73-135" in note("CFA") and "2017-553" in note("UM_OLD", "ar") and note("FOREIGN", "en").startswith("Amount")
assert "÷ 50" in prompt_rule("fr") and "50 FCFA = 1 MRU" in prompt_rule("en") and "A-UM" in prompt_rule("en")
assert set(amount_eras("une amende de 5 000 à 10 000 francs", "1966-03-01")) == {"CFA"}
assert set(amount_eras("80.000.000 A-UM, soit 8.000.000 N-UM", "2018-02-10")) == {"UM_OLD", "UM_NEW"}
assert amount_eras("dans un délai de huit (8) jours francs", "1995-05-02") == {}
print("currency: all tests pass")
from currency import converted_numbers
ctx = "Article 12 : est puni d'une amende de 200.000 à 1.000.000 ouguiyas."
assert converted_numbers("200 000 à 1 000 000 UM anciennes, soit 20 000 à 100 000 MRU aujourd'hui", ["20000", "100000"], ctx) == ["20000", "100000"]
assert converted_numbers("l'article 3 du décret n° 72-258 de 1972", ["258"], "amende de 2.580 ouguiyas") == []
assert converted_numbers("une bande de 200 mètres", ["200"], "2.000 ouguiyas") == []
assert converted_numbers("L'amende est de 30 000 MRU", ["30000"], ctx) == []
print("currency (conversion test): pass")
