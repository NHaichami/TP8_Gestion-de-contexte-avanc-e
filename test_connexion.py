import io
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from connexion import (
    ConnectionManager,
    Logger,
    executer_sur_plusieurs,
    executer_tache,
    tache_avec_erreur,
)

HEURE = datetime(2025, 6, 17, 14, 30, 12, 123456)
H = "[2025-06-17 14:30:12.123456]"


class BaseTest(unittest.TestCase):
    """Capture la sortie standard, fige l'heure et fournit un fichier de log temporaire."""

    def setUp(self) -> None:
        self.sortie = io.StringIO()
        patcher_sortie = patch("sys.stdout", self.sortie)
        patcher_sortie.start()
        self.addCleanup(patcher_sortie.stop)

        patcher_temps = patch("connexion.datetime")
        faux_datetime = patcher_temps.start()
        self.addCleanup(patcher_temps.stop)
        faux_datetime.now.return_value = HEURE

        self._dossier = tempfile.TemporaryDirectory()
        self.addCleanup(self._dossier.cleanup)
        self.log = Path(self._dossier.name) / "log.txt"

    def contenu_log(self) -> str:
        return self.log.read_text(encoding="utf-8")


class TestConnectionManager(BaseTest):
    def test_connexion_puis_deconnexion(self) -> None:
        with ConnectionManager("Serveur X"):
            pass
        self.assertEqual(
            self.sortie.getvalue(),
            f"{H} Connexion à Serveur X établie.\n{H} Déconnexion de Serveur X.\n",
        )

    def test_enter_retourne_le_gestionnaire(self) -> None:
        with ConnectionManager("Serveur X") as conn:
            self.assertEqual(conn.service_name, "Serveur X")

    def test_etat_connecte(self) -> None:
        conn = ConnectionManager("Serveur X")
        self.assertFalse(conn.connecte)
        with conn:
            self.assertTrue(conn.connecte)
        self.assertFalse(conn.connecte)

    def test_erreur_signalee_et_propagee(self) -> None:
        conn = ConnectionManager("Serveur X")
        with self.assertRaises(RuntimeError):
            with conn:
                raise RuntimeError("boom")
        self.assertFalse(conn.connecte)
        self.assertEqual(
            self.sortie.getvalue(),
            f"{H} Connexion à Serveur X établie.\n"
            f"{H} Déconnexion de Serveur X.\n"
            "Erreur détectée : RuntimeError — boom\n",
        )

    def test_nom_invalide(self) -> None:
        for nom in ("", "   ", None, 42):
            with self.subTest(nom=nom):
                with self.assertRaises(ValueError):
                    ConnectionManager(nom)


class TestLogger(BaseTest):
    def test_message_horodate(self) -> None:
        with Logger(self.log) as journal:
            journal.ecrire("message")
        self.assertEqual(self.contenu_log(), f"{H} message\n")

    def test_mode_ajout(self) -> None:
        for _ in range(2):
            with Logger(self.log) as journal:
                journal.ecrire("message")
        self.assertEqual(self.contenu_log().count("message"), 2)

    def test_ferme_apres_le_bloc(self) -> None:
        journal = Logger(self.log)
        self.assertTrue(journal.ferme)
        with journal:
            self.assertFalse(journal.ferme)
        self.assertTrue(journal.ferme)

    def test_erreur_journalisee_et_propagee(self) -> None:
        journal = Logger(self.log)
        with self.assertRaises(ValueError):
            with journal:
                raise ValueError("invalide")
        self.assertTrue(journal.ferme)
        self.assertEqual(self.contenu_log(), f"{H} Erreur : ValueError — invalide\n")

    def test_ecriture_hors_bloc(self) -> None:
        with self.assertRaises(RuntimeError):
            Logger(self.log).ecrire("message")


class TestComposition(BaseTest):
    def test_executer_tache(self) -> None:
        executer_tache("Serveur X", self.log)
        self.assertEqual(self.contenu_log(), f"{H} Tâche effectuée sur Serveur X\n")
        self.assertEqual(
            self.sortie.getvalue(),
            f"{H} Connexion à Serveur X établie.\n{H} Déconnexion de Serveur X.\n",
        )

    def test_tache_avec_erreur_propagee(self) -> None:
        with self.assertRaises(RuntimeError) as contexte:
            tache_avec_erreur("Base Y", self.log)
        self.assertEqual(str(contexte.exception), "Erreur de traitement")

    def test_tache_avec_erreur_sortie_et_log(self) -> None:
        with self.assertRaises(RuntimeError):
            tache_avec_erreur("Base Y", self.log)
        self.assertEqual(
            self.sortie.getvalue(),
            f"{H} Connexion à Base Y établie.\n"
            f"{H} Déconnexion de Base Y.\n"
            "Erreur détectée : RuntimeError — Erreur de traitement\n",
        )
        self.assertEqual(self.contenu_log(), f"{H} Erreur : RuntimeError — Erreur de traitement\n")

    def test_ressources_fermees_apres_erreur(self) -> None:
        ouverts = []
        vrai_open = open

        def espion(*args, **kwargs):
            fichier = vrai_open(*args, **kwargs)
            ouverts.append(fichier)
            return fichier

        with patch("connexion.open", espion, create=True):
            with self.assertRaises(RuntimeError):
                tache_avec_erreur("Base Y", self.log)
        self.assertEqual(len(ouverts), 1)
        self.assertTrue(all(f.closed for f in ouverts))

    def test_plusieurs_connexions_fermees_dans_lordre_inverse(self) -> None:
        executer_sur_plusieurs(["A", "B"], self.log)
        self.assertEqual(
            self.sortie.getvalue(),
            f"{H} Connexion à A établie.\n"
            f"{H} Connexion à B établie.\n"
            f"{H} Déconnexion de B.\n"
            f"{H} Déconnexion de A.\n",
        )
        self.assertEqual(
            self.contenu_log(),
            f"{H} Tâche effectuée sur A\n{H} Tâche effectuée sur B\n",
        )

    def test_log_conserve_entre_deux_executions(self) -> None:
        executer_tache("Serveur X", self.log)
        executer_tache("Serveur X", self.log)
        self.assertEqual(self.contenu_log().count("Tâche effectuée"), 2)


if __name__ == "__main__":
    unittest.main()