import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contexte import TempFileWriter, ouvrir_plusieurs, temp_file


class CasAvecDossier(unittest.TestCase):
    """Fournit un dossier temporaire pour les fichiers des tests."""

    def setUp(self) -> None:
        self._dossier = tempfile.TemporaryDirectory()
        self.addCleanup(self._dossier.cleanup)
        self.dossier = Path(self._dossier.name)
        self.chemin = self.dossier / "temp.txt"


class ContratGestionnaire:
    """Tests communs : TempFileWriter et temp_file doivent se comporter à l'identique."""

    def creer(self, ignorer: tuple = ()):
        raise NotImplementedError

    def test_fichier_present_dans_le_bloc(self) -> None:
        with self.creer():
            self.assertTrue(self.chemin.exists())

    def test_ecriture(self) -> None:
        with self.creer() as f:
            f.write("abc\n")
            f.flush()
            self.assertEqual(self.chemin.read_text(encoding="utf-8"), "abc\n")

    def test_ferme_et_supprime_apres_le_bloc(self) -> None:
        with self.creer() as f:
            f.write("x")
        self.assertTrue(f.closed)
        self.assertFalse(self.chemin.exists())

    def test_nettoyage_apres_exception(self) -> None:
        with self.assertRaises(RuntimeError):
            with self.creer() as f:
                raise RuntimeError("boom")
        self.assertTrue(f.closed)
        self.assertFalse(self.chemin.exists())

    def test_exception_ignoree(self) -> None:
        with self.creer(ignorer=(ValueError,)) as f:
            raise ValueError("ignorée")
        self.assertTrue(f.closed)
        self.assertFalse(self.chemin.exists())

    def test_exception_non_ignoree_propagee(self) -> None:
        with self.assertRaises(RuntimeError):
            with self.creer(ignorer=(ValueError,)):
                raise RuntimeError("boom")
        self.assertFalse(self.chemin.exists())

    def test_fichier_deja_supprime(self) -> None:
        with self.creer() as f:
            f.close()
            self.chemin.unlink()
        self.assertFalse(self.chemin.exists())

    def test_journalisation(self) -> None:
        with self.assertLogs("contexte", level="INFO") as journal:
            with self.creer():
                pass
        self.assertEqual(len(journal.output), 2)
        self.assertIn("Ouverture", journal.output[0])
        self.assertIn("suppression", journal.output[1])


class TestTempFileWriter(ContratGestionnaire, CasAvecDossier):
    def creer(self, ignorer: tuple = ()):
        return TempFileWriter(self.chemin, ignorer=ignorer)

    def test_chemin_par_defaut(self) -> None:
        self.assertEqual(TempFileWriter().filepath, Path("temp.txt"))

    def test_enter_retourne_le_fichier(self) -> None:
        gestionnaire = self.creer()
        with gestionnaire as f:
            self.assertIs(f, gestionnaire.f)


class TestTempFile(ContratGestionnaire, CasAvecDossier):
    def creer(self, ignorer: tuple = ()):
        return temp_file(self.chemin, ignorer=ignorer)


class TestOuvrirPlusieurs(CasAvecDossier):
    def setUp(self) -> None:
        super().setUp()
        self.chemins = [self.dossier / nom for nom in ("a.txt", "b.txt", "c.txt")]

    def test_ecriture_dans_tous_les_fichiers(self) -> None:
        with ouvrir_plusieurs(self.chemins) as fichiers:
            for fichier in fichiers:
                fichier.write("test\n")
        for chemin in self.chemins:
            self.assertEqual(chemin.read_text(encoding="utf-8"), "test\n")

    def test_tous_fermes_apres_le_bloc(self) -> None:
        with ouvrir_plusieurs(self.chemins) as fichiers:
            self.assertEqual(len(fichiers), 3)
            self.assertFalse(any(f.closed for f in fichiers))
        self.assertTrue(all(f.closed for f in fichiers))

    def test_tous_fermes_apres_exception(self) -> None:
        with self.assertRaises(RuntimeError):
            with ouvrir_plusieurs(self.chemins) as fichiers:
                fichiers[0].write("début\n")
                raise RuntimeError("boom")
        self.assertTrue(all(f.closed for f in fichiers))
        self.assertEqual(self.chemins[0].read_text(encoding="utf-8"), "début\n")

    def test_liste_vide(self) -> None:
        with ouvrir_plusieurs([]) as fichiers:
            self.assertEqual(fichiers, [])

    def test_echec_douverture_ferme_les_fichiers_deja_ouverts(self) -> None:
        chemins = self.chemins[:2] + [self.dossier / "absent" / "c.txt"]
        ouverts = []
        vrai_open = open

        def espion(*args, **kwargs):
            fichier = vrai_open(*args, **kwargs)
            ouverts.append(fichier)
            return fichier

        with patch("contexte.open", espion, create=True):
            with self.assertRaises(FileNotFoundError):
                with ouvrir_plusieurs(chemins):
                    pass
        self.assertEqual(len(ouverts), 2)
        self.assertTrue(all(f.closed for f in ouverts))


if __name__ == "__main__":
    unittest.main()