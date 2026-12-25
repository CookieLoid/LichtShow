"""The installation on Windows, with a fake app at its own address: nothing comes from the internet or goes into the
real Start menu."""
import http.server
import io
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
import zlib

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
START = """param([switch]$Prepare, [string]$Base, [switch]$NoBrowser)
if ($Prepare) { if (Test-Path "$PSScriptRoot\\stuk") { throw 'This version does not work on this PC.' }; New-Item -ItemType Directory -Force "$Base\\venv-NUMMER" | Out-Null; return "$Base\\venv-NUMMER" }
Write-Host 'GESTART VERSIE'
"""


def nummer(versie):
    return "%08x" % zlib.crc32(versie.encode())


def lees(naam):
    with open(os.path.join(ROOT, naam), "rb") as f:
        return f.read()


@unittest.skipUnless(sys.platform == "win32", "alleen op Windows")
class Geluid(unittest.TestCase):
    def test_installeren_bijwerken_verwijderen(self):
        """The sound program gets its own folder, runs without a window, keeps its pairing and leaves nothing behind."""
        t = tempfile.TemporaryDirectory(prefix="José Łuk ")
        self.addCleanup(t.cleanup)
        bron, doel, start = (os.path.join(t.name, n) for n in ("agent", "Licht Show Sound", "start"))
        os.mkdir(bron)
        for n in ("install-sound.ps1", "install-sound.bat"):
            with open(os.path.join(bron, n), "wb") as f:
                f.write(lees("agent/" + n))
        with open(os.path.join(bron, "sound.pyw"), "w") as f:  # keeps running, like the real one
            f.write("import time\nopen('sound.log', 'w').close()\ntime.sleep(60)\n")
        for n, d in (("pc.py", ""), ("video.py", ""), ("requirements.txt", ""), ("oud.json", "van mij")):
            with open(os.path.join(bron, n), "w") as f:
                f.write(d)

        def draai(*args):
            r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    os.path.join(bron, "install-sound.ps1"), "-Dir", doel, *args], stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, env={**os.environ, "LICHTSHOW_STARTUP": start}, timeout=90)
            return r.returncode

        def loopt():
            for _ in range(100):
                if os.path.exists(os.path.join(doel, "sound.log")):
                    return True
                time.sleep(0.1)
        self.addCleanup(draai, "-Uninstall")
        self.assertEqual(draai("-Pairing", os.path.join(bron, "oud.json")), 0)
        self.assertTrue(loopt())
        self.assertEqual(os.listdir(start), ["Licht Show Sound.lnk"])
        os.remove(os.path.join(doel, "sound.log"))
        self.assertEqual(draai(), 0)  # an update: stops the old one, starts the new one, still paired
        self.assertTrue(loopt())
        with open(os.path.join(doel, "pc-config.json")) as f:
            self.assertEqual(f.read(), "van mij")
        with open(os.path.join(doel, "eigen.txt"), "w") as f:
            f.write("van mij")
        self.assertEqual(draai("-Uninstall"), 0)
        self.assertEqual((os.listdir(doel), os.listdir(start)), (["eigen.txt"], []))
        self.assertEqual(draai("-Uninstall"), 1)  # nothing there any more


@unittest.skipUnless(sys.platform == "win32", "alleen op Windows")
class Installeren(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = {"/install-lichtshow.ps1": lees("install-lichtshow.ps1")}

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                d = cls.web.get(self.path)
                self.send_response(200 if d else 404)
                self.send_header("Content-Length", str(len(d or b"")))
                self.end_headers()
                self.wfile.write(d or b"")

            def log_message(self, *a):
                pass
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.basis = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="José Łuk ")
        self.addCleanup(t.cleanup)
        self.t = t.name
        self.map = self.pad("Licht Show")
        for m in ("menu", "bureau", "start", "temp"):
            os.mkdir(self.pad(m))
        self.zip("een")

    def pad(self, *p):
        return os.path.join(self.t, *p)

    def zip(self, versie, stuk=False):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for n, d in {"server/app.py": versie, "server/requirements-windows.txt": "",
                    "server/static/icon.ico": "", "agent/pc.py": "", "README.md": versie,
                         "start-windows.ps1": START.replace("VERSIE", versie).replace("NUMMER", nummer(versie)),
                             "install-lichtshow.ps1": self.web["/install-lichtshow.ps1"], **({"stuk": ""} if stuk
                             else {})}.items():
                z.writestr("LichtShow-main/" + n, d)
        self.web["/main.zip"] = b.getvalue()

    def draai(self, *args, antwoord="", bestand="install-lichtshow.bat", **env):
        env = {**os.environ, "TEMP": self.pad("temp"), "TMP": self.pad("temp"),
                "LICHTSHOW_ZIP": self.basis + "/main.zip", "LICHTSHOW_SCRIPT": self.basis + "/install-lichtshow.ps1",
               "LICHTSHOW_DIR": self.map, "LICHTSHOW_STARTMENU": self.pad("menu"),
                   "LICHTSHOW_DESKTOP": self.pad("bureau"), "LICHTSHOW_STARTUP": self.pad("start"), **env}
        if bestand.endswith(".bat"):
            cmd = ["cmd", "/c", os.path.abspath(os.path.join(ROOT, bestand)), *args]
        else:
            cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", bestand, *args]
        r = subprocess.run(cmd, input=antwoord.encode(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                timeout=90)
        return r.stdout.decode("oem", "replace")

    def versie(self):
        with open(os.path.join(self.map, "server", "app.py")) as f:
            return f.read()

    def bewaar(self):
        """Settings, a pairing from the PC program and the user's own file."""
        for n in ("data/config.json", "agent/pc-config.json", "eigen.txt"):
            os.makedirs(os.path.dirname(os.path.join(self.map, n)), exist_ok=True)
            with open(os.path.join(self.map, n), "w") as f:
                f.write("van mij")

    def bewaard(self, *namen):
        for n in namen or ("data/config.json", "agent/pc-config.json", "eigen.txt"):
            with open(os.path.join(self.map, n)) as f:
                self.assertEqual(f.read(), "van mij")

    def schoon(self):
        """No half-finished work left behind."""
        self.assertFalse({"new", "swap", "trash"} & set(os.listdir(self.map)))

    def test_map_met_andere_bestanden(self):
        """A folder that does not belong to Licht Show stays as it was down to the last file: also when uninstalling.
        """
        mijn = ("docs/scriptie.txt", "tests/mijn.py", "venv/x.txt", "venv-other/x.txt", "new/x.txt", "swap/x.txt",
                "trash/x.txt", "server/x.txt", "README.md", "LICENSE")
        for n in mijn:
            os.makedirs(os.path.dirname(os.path.join(self.map, n)), exist_ok=True)
            with open(os.path.join(self.map, n), "w") as f:
                f.write("van mij")
        alles = sorted(os.listdir(self.map))
        los = self.pad("temp", "los.ps1")
        with open(los, "wb") as f:
            f.write(lees("install-lichtshow.ps1"))
        for args, zin in (((), "already has other files"), (("-Uninstall",), "There is no Licht Show")):
            self.assertIn(zin, " ".join(self.draai("-Dir", self.map, *args, antwoord="y\ny\n", bestand=los).split()))
            self.assertEqual(sorted(os.listdir(self.map)), alles)
            self.bewaard(*mijn)

    def test_eigen_venv_blijft(self):
        self.draai(antwoord="n\n")
        os.mkdir(os.path.join(self.map, "venv-other"))
        self.draai(antwoord="n\n")
        self.assertIn("venv-other", os.listdir(self.map))
        self.draai("-Uninstall", antwoord="y\ny\n", bestand=os.path.join(self.map, "install-lichtshow.ps1"))
        self.assertEqual(os.listdir(self.map), ["venv-other"])

    def test_vierkante_haken(self):
        self.assertIn("square brackets", " ".join(self.draai(LICHTSHOW_DIR=self.pad("[apps]")).split()))
        self.assertFalse(os.path.exists(self.pad("[apps]")))

    def test_installeren_bijwerken_verwijderen(self):
        o = self.draai(antwoord="y\n")
        self.assertIn("GESTART een", o)
        self.assertEqual(sorted(os.listdir(self.pad("menu", "Licht Show"))),
                ["Licht Show with phone or tablet.lnk", "Licht Show.lnk", "Uninstall Licht Show.lnk",
                "Update Licht Show.lnk"])
        self.assertEqual((os.listdir(self.pad("bureau")), os.listdir(self.pad("start"))),
                (["Licht Show.lnk"], ["Licht Show.lnk"]))
        with open(self.pad("bureau", "Licht Show.lnk"), "rb") as f:
            # also with letters outside the code page
            self.assertIn(os.path.join(self.map, "start-windows.ps1").encode("utf-16-le"), f.read())
        self.schoon()
        self.bewaar()
        os.remove(self.pad("bureau", "Licht Show.lnk"))
        self.zip("twee")
        o = self.draai(bestand=os.path.join(self.map, "install-lichtshow.ps1"))  # the Update shortcut
        self.assertIn("GESTART twee", o)
        self.assertEqual(self.versie(), "twee")
        # a deleted shortcut does not come back
        self.assertEqual(os.listdir(self.pad("bureau")), [])
        self.assertEqual([m for m in os.listdir(self.map) if m.startswith("venv")], ["venv-" + nummer("twee")])
        self.bewaard()
        self.schoon()
        weg = os.path.join(self.map, "install-lichtshow.ps1")
        self.assertIn("Nothing was removed", self.draai("-Uninstall", bestand=weg, antwoord="n\n"))
        self.assertEqual(self.versie(), "twee")
        self.draai("-Uninstall", bestand=weg, antwoord="y\nn\n")
        self.assertEqual(sorted(os.listdir(self.map)), [".licht-show", "data", "eigen.txt"])
        self.bewaard("data/config.json", "eigen.txt")
        self.assertEqual((os.listdir(self.pad("menu")), os.listdir(self.pad("start"))), ([], []))
        # reinstalling finds the settings again
        self.draai(antwoord="n\n")
        self.bewaard("data/config.json", "eigen.txt")
        self.assertEqual(os.listdir(self.pad("start")), [])
        os.remove(os.path.join(self.map, "eigen.txt"))
        self.draai("-Uninstall", bestand=weg, antwoord="y\ny\n")
        self.assertFalse(os.path.exists(self.map))

    def test_mislukte_download_laat_alles_heel(self):
        self.draai()
        self.bewaar()
        self.zip("twee", stuk=True)
        heel = self.web["/main.zip"]
        for zip, melding in ((heel[:len(heel) // 2], "damaged"), (b"<html>", "damaged"),
                (None, "Could not download"), (heel, "does not work on this PC")):
            self.web["/main.zip"] = zip
            o = self.draai()
            self.assertIn(melding, o)
            self.assertIn("still works", " ".join(o.split()))
            self.assertEqual(self.versie(), "een")
            self.assertTrue(os.path.isdir(os.path.join(self.map, "venv-" + nummer("een"))))
            self.bewaard()
            self.schoon()

    def test_geen_internet(self):
        dood = "http://127.0.0.1:9/"
        self.assertIn("Could not reach GitHub", self.draai(LICHTSHOW_SCRIPT=dood))
        self.assertFalse(os.path.exists(self.map))
        self.assertIn("Check your internet connection", " ".join(self.draai(LICHTSHOW_ZIP=dood).split()))
        self.assertFalse(os.path.exists(os.path.join(self.map, "server")))

    def test_wissel_halverwege_afgebroken(self):
        """The power went out during the swap: next time the previous version is put back first, even without
        internet."""
        self.draai()
        self.bewaar()
        os.mkdir(os.path.join(self.map, "swap"))
        os.rename(os.path.join(self.map, "server"), os.path.join(self.map, "swap", "server"))
        os.mkdir(os.path.join(self.map, "server"))
        self.assertIn("previous version back", self.draai(LICHTSHOW_ZIP="http://127.0.0.1:9/"))
        self.assertEqual(self.versie(), "een")
        self.bewaard()
        self.schoon()

    def test_bestand_in_gebruik(self):
        """A locked file blocks the swap: then everything comes back."""
        self.draai()
        self.zip("twee")
        with open(os.path.join(self.map, "server", "app.py")):
            self.assertIn("previous version is back", " ".join(self.draai().split()))
        self.assertEqual(self.versie(), "een")
        self.schoon()

    def test_regel_in_powershell(self):
        """irm ... | iex, in a PowerShell that is itself not allowed to run scripts."""
        env = {**os.environ, "TEMP": self.pad("temp"), "TMP": self.pad("temp"),
                "LICHTSHOW_ZIP": self.basis + "/main.zip", "LICHTSHOW_SCRIPT": self.basis + "/install-lichtshow.ps1",
               "LICHTSHOW_DIR": self.map, "LICHTSHOW_STARTMENU": self.pad("menu"),
                   "LICHTSHOW_DESKTOP": self.pad("bureau"), "LICHTSHOW_STARTUP": self.pad("start")}
        o = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Restricted", "-Command",
                "irm $env:LICHTSHOW_SCRIPT | iex; 'nog open'"],
                input=b"n\n",
                           capture_output=True, env=env, timeout=90).stdout.decode("oem", "replace")
        self.assertIn("GESTART een", o)
        self.assertIn("nog open", o)

    def test_bestanden(self):
        """The downloaded file comes from GitHub without conversion: it must have Windows line endings itself. And
        PowerShell 5.1 does not read accents without a BOM."""
        b = lees("install-lichtshow.bat")
        self.assertEqual(b.count(b"\n"), b.count(b"\r\n"))
        for n in ("install-lichtshow.bat", "install-lichtshow.ps1", "start-windows.bat", "start-windows.ps1"):
            self.assertTrue(lees(n).isascii(), n)
