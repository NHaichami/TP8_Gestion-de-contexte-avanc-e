"""Exercice 1 : gestionnaires de contexte (classe, contextmanager, ExitStack)."""

import logging
from contextlib import ExitStack, contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)


class TempFileWriter:
    """Écrit dans un fichier temporaire, supprimé automatiquement à la sortie du bloc `with`.

    Les exceptions listées dans `ignorer` sont absorbées (reprise sur exception) ;
    toutes les autres sont propagées après le nettoyage.
    """

    def __init__(self, chemin: str = "temp.txt", ignorer: tuple = ()) -> None:
        self.filepath = Path(chemin)
        self._ignorer = tuple(ignorer)
        self.f = None

    def __enter__(self):
        self.f = self.filepath.open("w", encoding="utf-8")
        logger.info("Ouverture de %s", self.filepath)
        return self.f

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        try:
            self.f.close()
        finally:
            # Le fichier est supprimé même si la fermeture échoue.
            self.filepath.unlink(missing_ok=True)
        logger.info("Fermeture et suppression de %s", self.filepath)
        if exc_type is not None and issubclass(exc_type, self._ignorer):
            logger.warning("Exception ignorée : %s : %s", exc_type.__name__, exc_val)
            return True
        return False


@contextmanager
def temp_file(chemin: str = "temp.txt", ignorer: tuple = ()):
    """Version `contextmanager` de TempFileWriter."""
    path = Path(chemin)
    f = path.open("w", encoding="utf-8")
    logger.info("Ouverture de %s", path)
    try:
        yield f
    except tuple(ignorer) as erreur:
        logger.warning("Exception ignorée : %s : %s", type(erreur).__name__, erreur)
    finally:
        try:
            f.close()
        finally:
            path.unlink(missing_ok=True)
        logger.info("Fermeture et suppression de %s", path)


@contextmanager
def ouvrir_plusieurs(chemins, mode: str = "w", encoding: str = "utf-8"):
    """Ouvre plusieurs fichiers et les ferme tous, même en cas d'erreur.

    Si l'ouverture d'un fichier échoue, ceux déjà ouverts sont fermés.
    """
    with ExitStack() as stack:
        fichiers = []
        for chemin in chemins:
            fichiers.append(stack.enter_context(open(chemin, mode, encoding=encoding)))
            logger.info("Ouverture de %s", chemin)
        yield fichiers
    logger.info("%d fichier(s) fermé(s)", len(fichiers))


def main() -> None:
    logging.basicConfig(
        filename="contexte.log",
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        encoding="utf-8",
    )

    print("Partie 1 : TempFileWriter")
    with TempFileWriter() as f:
        f.write("Contenu temporaire\n")
        f.flush()
        print("  contenu :", Path("temp.txt").read_text(encoding="utf-8").strip())
    print("  fichier supprimé :", not Path("temp.txt").exists())

    print("Partie 2 : temp_file")
    with temp_file() as f:
        f.write("Autre test\n")
        f.flush()
        print("  contenu :", Path("temp.txt").read_text(encoding="utf-8").strip())
    print("  fichier supprimé :", not Path("temp.txt").exists())

    print("Partie 3 : ExitStack")
    chemins = ["a.txt", "b.txt", "c.txt"]
    with ouvrir_plusieurs(chemins) as fichiers:
        for fichier in fichiers:
            fichier.write("test\n")
    print("  fichiers fermés :", all(fichier.closed for fichier in fichiers))
    for chemin in chemins:
        Path(chemin).unlink()

    print("Extension : reprise sur exception")
    with temp_file(ignorer=(ValueError,)) as f:
        f.write("x")
        raise ValueError("erreur ignorée")
    print("  le programme continue")


if __name__ == "__main__":
    main()