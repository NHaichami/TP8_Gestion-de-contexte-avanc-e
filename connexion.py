"""Exercice 2 : connexion simulée et journal de log, composés avec ExitStack."""

from contextlib import ExitStack
from datetime import datetime


class Logger:
    """Gestionnaire de contexte qui écrit dans un fichier de log (mode ajout).

    Chaque message est horodaté automatiquement. Une erreur survenant dans le
    bloc `with` est inscrite dans le journal avant la fermeture du fichier.
    """

    def __init__(self, chemin: str = "log.txt") -> None:
        self._chemin = chemin
        self._fichier = None

    @property
    def ferme(self) -> bool:
        return self._fichier is None or self._fichier.closed

    def __enter__(self) -> "Logger":
        self._fichier = open(self._chemin, "a", encoding="utf-8")
        return self

    def ecrire(self, message: str) -> None:
        if self.ferme:
            raise RuntimeError("Le journal n'est pas ouvert.")
        self._fichier.write(f"[{datetime.now()}] {message}\n")

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        try:
            if exc_type is not None:
                self.ecrire(f"Erreur : {exc_type.__name__} — {exc_value}")
        finally:
            self._fichier.close()
        return False


class ConnectionManager:
    """Simule une connexion à un service : connexion à l'entrée, déconnexion à la sortie."""

    def __init__(self, service_name: str) -> None:
        if not isinstance(service_name, str) or not service_name.strip():
            raise ValueError("Le nom du service est obligatoire.")
        self.service_name = service_name
        self._connecte = False

    @property
    def connecte(self) -> bool:
        return self._connecte

    def __enter__(self) -> "ConnectionManager":
        self._connecte = True
        print(f"[{datetime.now()}] Connexion à {self.service_name} établie.")
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        self._connecte = False
        print(f"[{datetime.now()}] Déconnexion de {self.service_name}.")
        if exc_type:
            print(f"Erreur détectée : {exc_type.__name__} — {exc_value}")
        return False  # l'exception n'est pas absorbée


def executer_tache(service_name: str, chemin_log: str = "log.txt") -> None:
    """Partie 2 : un fichier de log et une connexion, gérés par ExitStack."""
    with ExitStack() as stack:
        log = stack.enter_context(Logger(chemin_log))
        conn = stack.enter_context(ConnectionManager(service_name))
        log.ecrire(f"Tâche effectuée sur {conn.service_name}")


def tache_avec_erreur(service_name: str, chemin_log: str = "log.txt") -> None:
    """Partie 3 : une erreur dans le bloc ; les deux ressources sont fermées proprement."""
    with ExitStack() as stack:
        stack.enter_context(Logger(chemin_log))
        stack.enter_context(ConnectionManager(service_name))
        raise RuntimeError("Erreur de traitement")


def executer_sur_plusieurs(services, chemin_log: str = "log.txt") -> None:
    """Extension : plusieurs connexions ouvertes ensemble, fermées dans l'ordre inverse."""
    with ExitStack() as stack:
        log = stack.enter_context(Logger(chemin_log))
        connexions = [stack.enter_context(ConnectionManager(nom)) for nom in services]
        for conn in connexions:
            log.ecrire(f"Tâche effectuée sur {conn.service_name}")


def main() -> None:
    executer_tache("Serveur X")
    try:
        tache_avec_erreur("Base Y")
    except RuntimeError as erreur:
        print("Erreur interceptée :", erreur)


if __name__ == "__main__":
    main()