import io
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from batch_processor import BatchProcessor, BatchProcessorError, main

HEURE = datetime(2025, 6, 17, 14, 30, 12, 123456)
H = "[2025-06-17 14:30:12]"


class BaseTest(unittest.TestCase):
    """Dossier temporaire, heure figée et utilitaires de lecture/écriture."""

    def setUp(self) -> None:
        patcher_temps = patch("batch_processor.datetime")
        faux_datetime = patcher_temps.start()
        self.addCleanup(patcher_temps.stop)
        faux_datetime.now.return_value = HEURE

        self._dossier = tempfile.TemporaryDirectory()
        self.addCleanup(self._dossier.cleanup)
        self.dossier = Path(self._dossier.name)
        self.csv = self.dossier / "operations.csv"
        self.journal = self.dossier / "journal.log"

    def ecrire_csv(self, contenu: str) -> None:
        self.csv.write_text(contenu, encoding="utf-8")

    def lire_journal(self) -> list:
        return self.journal.read_text(encoding="utf-8").splitlines()

    def lot(self) -> BatchProcessor:
        return BatchProcessor(str(self.csv), str(self.journal))


class TestTraitementNominal(BaseTest):
    def test_resultats(self) -> None:
        self.ecrire_csv("doubler;5\ncarre;4\n\nnegatif;7.5\n")
        with self.lot() as lot:
            resultats = lot.traiter()
        self.assertEqual(
            resultats, ["doubler(5) = 10", "carre(4) = 16", "negatif(7.5) = -7.5"]
        )

    def test_journal_complet(self) -> None:
        self.ecrire_csv("doubler;5\ncarre;4\n\nnegatif;7.5\n")
        with self.lot() as lot:
            lot.traiter()
        self.assertEqual(
            self.lire_journal(),
            [
                f"{H} Début du lot : {self.csv}",
                f"{H} Début ligne 1",
                f"{H} Fin ligne 1 : doubler(5) = 10",
                f"{H} Début ligne 2",
                f"{H} Fin ligne 2 : carre(4) = 16",
                f"{H} Début ligne 4",
                f"{H} Fin ligne 4 : negatif(7.5) = -7.5",
                f"{H} Fin du lot : 3 ligne(s) traitée(s)",
            ],
        )

    def test_fichier_vide(self) -> None:
        self.ecrire_csv("")
        with self.lot() as lot:
            self.assertEqual(lot.traiter(), [])
        self.assertEqual(self.lire_journal()[-1], f"{H} Fin du lot : 0 ligne(s) traitée(s)")

    def test_espaces_autour_des_champs(self) -> None:
        self.ecrire_csv(" doubler ; 5 \n")
        with self.lot() as lot:
            self.assertEqual(lot.traiter(), ["doubler(5) = 10"])

    def test_bom_ignore(self) -> None:
        self.csv.write_bytes(b"\xef\xbb\xbfdoubler;5\n")
        with self.lot() as lot:
            self.assertEqual(lot.traiter(), ["doubler(5) = 10"])

    def test_journal_en_mode_ajout(self) -> None:
        self.ecrire_csv("doubler;5\n")
        for _ in range(2):
            with self.lot() as lot:
                lot.traiter()
        debuts = [ligne for ligne in self.lire_journal() if "Début du lot" in ligne]
        self.assertEqual(len(debuts), 2)

    def test_enter_retourne_le_gestionnaire(self) -> None:
        self.ecrire_csv("")
        lot = self.lot()
        with lot as obtenu:
            self.assertIs(obtenu, lot)
            self.assertFalse(lot.ferme)
        self.assertTrue(lot.ferme)


class TestLignesInvalides(BaseTest):
    def test_chaque_cas_invalide(self) -> None:
        cas = {
            "une seule colonne": "doubler\n",
            "trop de colonnes": "doubler;1;2\n",
            "opération inconnue": "tripler;3\n",
            "valeur non numérique": "doubler;abc\n",
            "dépassement": "carre;1e200\n",
        }
        for nom, contenu in cas.items():
            with self.subTest(nom):
                self.journal.unlink(missing_ok=True)
                self.ecrire_csv(contenu)
                lot = self.lot()
                with self.assertRaises(BatchProcessorError):
                    with lot:
                        lot.traiter()
                self.assertTrue(lot.ferme)
                journal = self.lire_journal()
                self.assertIn("Échec ligne 1", journal[-2])
                self.assertIn("Lot interrompu", journal[-1])

    def test_le_lot_sarrete_a_la_premiere_erreur(self) -> None:
        self.ecrire_csv("doubler;5\ntripler;1\ncarre;2\n")
        with self.assertRaises(BatchProcessorError):
            with self.lot() as lot:
                lot.traiter()
        journal = "\n".join(self.lire_journal())
        self.assertIn("Fin ligne 1", journal)
        self.assertIn("Échec ligne 2", journal)
        self.assertNotIn("Début ligne 3", journal)

    def test_numero_de_ligne_compte_les_lignes_vides(self) -> None:
        self.ecrire_csv("doubler;5\n\ndoubler;abc\n")
        with self.assertRaisesRegex(BatchProcessorError, "Ligne 3 invalide"):
            with self.lot() as lot:
                lot.traiter()

    def test_octets_illisibles(self) -> None:
        self.csv.write_bytes(b"doubler;\xff\n")
        with self.assertRaisesRegex(BatchProcessorError, "Lecture impossible"):
            with self.lot() as lot:
                lot.traiter()
        self.assertIn("Lot interrompu", self.lire_journal()[-1])


class TestGestionDesRessources(BaseTest):
    def test_exception_du_bloc_propagee_et_journalisee(self) -> None:
        self.ecrire_csv("doubler;5\n")
        lot = self.lot()
        with self.assertRaises(RuntimeError):
            with lot:
                raise RuntimeError("boom")
        self.assertTrue(lot.ferme)
        self.assertEqual(self.lire_journal()[-1], f"{H} Lot interrompu (RuntimeError : boom)")

    def test_les_deux_fichiers_sont_fermes_apres_une_erreur(self) -> None:
        self.ecrire_csv("tripler;1\n")
        ouverts = []
        vrai_open = open

        def espion(*args, **kwargs):
            fichier = vrai_open(*args, **kwargs)
            ouverts.append(fichier)
            return fichier

        with patch("batch_processor.open", espion, create=True):
            with self.assertRaises(BatchProcessorError):
                with self.lot() as lot:
                    lot.traiter()
        self.assertEqual(len(ouverts), 2)
        self.assertTrue(all(f.closed for f in ouverts))

    def test_csv_introuvable(self) -> None:
        with self.assertRaisesRegex(BatchProcessorError, "Ouverture impossible"):
            with self.lot():
                pass
        self.assertFalse(self.journal.exists())

    def test_journal_inaccessible_ferme_le_csv(self) -> None:
        self.ecrire_csv("doubler;5\n")
        self.journal.mkdir()  # un dossier à la place du fichier de journal
        ouverts = []
        vrai_open = open

        def espion(*args, **kwargs):
            fichier = vrai_open(*args, **kwargs)
            ouverts.append(fichier)
            return fichier

        with patch("batch_processor.open", espion, create=True):
            with self.assertRaisesRegex(BatchProcessorError, "Ouverture impossible"):
                with self.lot():
                    pass
        self.assertEqual(len(ouverts), 1)
        self.assertTrue(ouverts[0].closed)

    def test_traiter_hors_du_bloc_with(self) -> None:
        self.ecrire_csv("doubler;5\n")
        with self.assertRaises(BatchProcessorError):
            self.lot().traiter()

    def test_double_ouverture_refusee(self) -> None:
        self.ecrire_csv("")
        lot = self.lot()
        with lot:
            with self.assertRaises(BatchProcessorError):
                lot.__enter__()


class TestMain(BaseTest):
    def executer(self, *arguments: str) -> tuple:
        sortie = io.StringIO()
        with redirect_stdout(sortie):
            code = main(list(arguments))
        return code, sortie.getvalue()

    def test_succes(self) -> None:
        self.ecrire_csv("doubler;5\ncarre;4\n\nnegatif;7.5\n")
        code, texte = self.executer(str(self.csv), str(self.journal))
        self.assertEqual(code, 0)
        self.assertEqual(
            texte,
            "doubler(5) = 10\ncarre(4) = 16\nnegatif(7.5) = -7.5\n3 opération(s) traitée(s).\n",
        )

    def test_fichier_introuvable(self) -> None:
        code, texte = self.executer(str(self.csv), str(self.journal))
        self.assertEqual(code, 1)
        self.assertIn("Erreur : Ouverture impossible", texte)

    def test_ligne_invalide(self) -> None:
        self.ecrire_csv("tripler;3\n")
        code, texte = self.executer(str(self.csv), str(self.journal))
        self.assertEqual(code, 1)
        self.assertIn("opération inconnue", texte)


if __name__ == "__main__":
    unittest.main()