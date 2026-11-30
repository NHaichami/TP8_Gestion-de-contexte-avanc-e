"""Exercice 3 : traitement par lot d'un fichier CSV, avec journal automatique."""

import csv
from contextlib import ExitStack
from datetime import datetime

SEPARATEUR = ";"
OPERATIONS = {
    "doubler": lambda valeur: valeur * 2,
    "carre": lambda valeur: valeur ** 2,
    "negatif": lambda valeur: -valeur,
}


class BatchProcessorError(Exception):
    """Erreur d'ouverture, de lecture, d'écriture ou de traitement d'un lot."""


class BatchProcessor:
    """Gestionnaire de contexte qui traite un CSV d'opérations (`operation;valeur`).

    - ouvre le CSV et `journal.log` (mode ajout), et les ferme tous les deux
      quoi qu'il arrive ;
    - journalise le début et la fin du lot, ainsi que de chaque ligne ;
    - convertit les erreurs d'ouverture, de lecture et d'écriture en
      `BatchProcessorError`.
    """

    def __init__(self, chemin_csv: str, chemin_journal: str = "journal.log") -> None:
        self._chemin_csv = chemin_csv
        self._chemin_journal = chemin_journal
        self._pile = None
        self._csv = None
        self._journal = None
        self._traitees = 0

    @property
    def ferme(self) -> bool:
        return self._pile is None

    def __enter__(self) -> "BatchProcessor":
        if self._pile is not None:
            raise BatchProcessorError("Le gestionnaire est déjà ouvert.")
        self._traitees = 0
        with ExitStack() as pile:
            try:
                self._csv = pile.enter_context(
                    open(self._chemin_csv, newline="", encoding="utf-8-sig")
                )
                self._journal = pile.enter_context(
                    open(self._chemin_journal, "a", encoding="utf-8")
                )
            except OSError as erreur:
                self._csv = self._journal = None
                raise BatchProcessorError(f"Ouverture impossible : {erreur}") from erreur
            self._pile = pile.pop_all()  # les fichiers restent ouverts après ce bloc

        try:
            self._journaliser(f"Début du lot : {self._chemin_csv}")
        except BatchProcessorError:
            self._liberer()
            raise
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        try:
            if exc_type is None:
                self._journaliser(f"Fin du lot : {self._traitees} ligne(s) traitée(s)")
            else:
                self._journaliser(f"Lot interrompu ({exc_type.__name__} : {exc_value})")
        finally:
            self._liberer()
        return False  # l'exception éventuelle est propagée

    def _liberer(self) -> None:
        """Ferme les deux fichiers."""
        try:
            if self._pile is not None:
                self._pile.close()
        finally:
            self._pile = self._csv = self._journal = None

    def _journaliser(self, message: str) -> None:
        try:
            self._journal.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {message}\n")
            self._journal.flush()
        except (OSError, ValueError, AttributeError) as erreur:
            raise BatchProcessorError(f"Écriture du journal impossible : {erreur}") from erreur

    def traiter(self) -> list:
        """Traite chaque ligne du CSV et retourne la description des résultats.

        Les lignes vides sont ignorées. Une ligne invalide interrompt le lot.
        """
        if self._csv is None:
            raise BatchProcessorError("Le gestionnaire doit être utilisé dans un bloc with.")
        lecteur = csv.reader(self._csv, delimiter=SEPARATEUR)
        resultats = []
        try:
            for ligne in lecteur:
                if not any(champ.strip() for champ in ligne):
                    continue
                resultats.append(self._traiter_ligne(lecteur.line_num, ligne))
        except (OSError, csv.Error, UnicodeDecodeError) as erreur:
            raise BatchProcessorError(f"Lecture impossible : {erreur}") from erreur
        return resultats

    def _traiter_ligne(self, numero: int, ligne: list) -> str:
        self._journaliser(f"Début ligne {numero}")
        try:
            nom, texte, resultat = self._calculer(ligne)
        except ValueError as erreur:
            self._journaliser(f"Échec ligne {numero} : {erreur}")
            raise BatchProcessorError(f"Ligne {numero} invalide : {erreur}") from erreur
        description = f"{nom}({texte}) = {resultat:g}"
        self._traitees += 1
        self._journaliser(f"Fin ligne {numero} : {description}")
        return description

    @staticmethod
    def _calculer(ligne: list) -> tuple:
        """Valide une ligne `operation;valeur` et calcule son résultat."""
        if len(ligne) != 2:
            raise ValueError("2 colonnes attendues (operation;valeur)")
        nom, texte = (champ.strip() for champ in ligne)
        if nom not in OPERATIONS:
            raise ValueError(f"opération inconnue ({nom!r})")
        try:
            valeur = float(texte)
        except ValueError:
            raise ValueError(f"valeur non numérique ({texte!r})") from None
        try:
            return nom, texte, OPERATIONS[nom](valeur)
        except OverflowError:
            raise ValueError("résultat trop grand") from None


def main(arguments: list) -> int:
    """Traite un CSV d'opérations. Retourne le code de sortie (0 = succès, 1 = erreur)."""
    chemin_csv = arguments[0] if arguments else "operations.csv"
    chemin_journal = arguments[1] if len(arguments) > 1 else "journal.log"

    try:
        with BatchProcessor(chemin_csv, chemin_journal) as lot:
            resultats = lot.traiter()
    except BatchProcessorError as erreur:
        print(f"Erreur : {erreur}")
        return 1

    for description in resultats:
        print(description)
    print(f"{len(resultats)} opération(s) traitée(s).")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main(sys.argv[1:]))