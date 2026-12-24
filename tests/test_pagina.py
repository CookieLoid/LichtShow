"""De pagina zonder browser: wat er in de bestanden vast moet staan om de knoppen en het podium goed te tonen."""
import json
import os
import re
import unittest

SRV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server", "static")


def bron(naam):
    with open(os.path.join(SRV, naam), encoding="utf8") as f:
        return f.read()


class Indeling(unittest.TestCase):
    def test_niets_tonen_voor_de_eerste_stand(self):
        self.assertIn('<body class="simple waiting">', bron("index.html"))
        self.assertRegex(bron("style.css"), r"\.waiting #app \{ visibility: hidden")
        # ook als er iets misgaat bij het tekenen
        self.assertRegex(bron("app.js"), r'finally \{ document\.body\.classList\.remove\("waiting"\)')

    def test_spots_op_de_vloer_staan_niet_voor_de_artiesten(self):
        js = bron("stages.js")
        podia = json.JSONDecoder().raw_decode(js[js.index("STAGES = ") + 9:])[0]
        self.assertGreaterEqual(len(podia), 4)
        for naam, d in podia.items():
            b = d["band"]
            for o in d["items"]:
                if (o["type"] == "spot" and 90 < o.get("turn", 0) % 360 < 270 and abs(o["x"] - 0.5) < b["w"] / 2
                        and o["y"] > b["y"] - b["h"]):
                    # de bovenkant van de spot blijft onder hun voeten
                    self.assertGreaterEqual(o["y"] - 0.87 * o["h"], b["y"] - 0.005, naam)

    def test_plaatsen_in_de_bouwer_zijn_vertaald(self):
        woorden = bron("words.js")
        for w in ("top", "middle", "bottom", "left", "right", "top left", "top right", "bottom left", "bottom right",
                "Show all lights", "Show fewer"):
            self.assertIn(f'["{w}", ', woorden)
        self.assertEqual(len(re.findall(r'"Bosplek"', woorden)), 1)


if __name__ == "__main__":
    unittest.main()
