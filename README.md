# TP8_Gestion-de-contexte-avanc-e
# Lab : Gestionnaires de contexte en Python

## Objectif pédagogique

Comprendre et implémenter des gestionnaires de contexte : méthodes `__enter__`
et `__exit__`, décorateur `contextlib.contextmanager` et `contextlib.ExitStack`.
Le lab traite des cas réels : fichiers temporaires, connexions simulées,
journalisation et traitement par lot, avec un nettoyage garanti même en cas
d'erreur.

## Structure du projet

```
lab_contextes/
├── contexte.py               # Exercice 1 : TempFileWriter, temp_file, ouvrir_plusieurs
├── test_contexte.py          # Exercice 1 : tests
├── connexion.py              # Exercice 2 : ConnectionManager, Logger, tâches
├── test_connexion.py         # Exercice 2 : tests
├── batch_processor.py        # Exercice 3 : BatchProcessor
├── test_batch_processor.py   # Exercice 3 : tests
├── operations.csv            # Exemple pour l'exercice 3
└── README.md
```

Les fichiers `contexte.log`, `log.txt` et `journal.log` sont générés à
l'exécution.

## Prérequis

- Python 3.9 ou supérieur
- Aucune bibliothèque externe (modules standard uniquement)

## Rappel : le protocole d'un gestionnaire de contexte

| Méthode                                   | Rôle                                                            |
|-------------------------------------------|-----------------------------------------------------------------|
| `__enter__()`                             | Acquiert la ressource ; sa valeur de retour est liée par `as`   |
| `__exit__(exc_type, exc_val, exc_tb)`     | Libère la ressource ; retourner `True` absorbe l'exception, `False` la propage |

## Exercice 1 : TempFileWriter, temp_file et ExitStack

**Fichiers :** `contexte.py`, `test_contexte.py`

| Élément                        | Rôle                                                                  |
|--------------------------------|-----------------------------------------------------------------------|
| `TempFileWriter`               | Version classe : écrit dans `temp.txt`, supprimé à la sortie du bloc  |
| `temp_file`                    | Même comportement avec `@contextmanager` (`try / finally` autour de `yield`) |
| `ouvrir_plusieurs(chemins)`    | Ouvre plusieurs fichiers avec `ExitStack`, tous fermés même en cas d'erreur |

### Extensions réalisées

1. **Logs d'ouverture et de fermeture** : module `logging`, écrits dans `contexte.log`.
2. **Reprise sur exception** : le paramètre `ignorer=(ValueError,)` absorbe les
   exceptions listées ; les autres sont propagées après le nettoyage.
3. **Connexions réseau ou base de données** : traitées dans l'exercice 2
   (`ConnectionManager`).

### Exécution

```
python contexte.py
```

```
Partie 1 : TempFileWriter
  contenu : Contenu temporaire
  fichier supprimé : True
Partie 2 : temp_file
  contenu : Autre test
  fichier supprimé : True
Partie 3 : ExitStack
  fichiers fermés : True
Extension : reprise sur exception
  le programme continue
```

## Exercice 2 : ConnectionManager et journal de log

**Fichiers :** `connexion.py`, `test_connexion.py`

| Élément                    | Rôle                                                                   |
|----------------------------|------------------------------------------------------------------------|
| `ConnectionManager`        | Simule une connexion : trace à l'entrée, déconnexion et erreur à la sortie |
| `Logger`                   | Gestionnaire de contexte du fichier de log, avec horodatage automatique |
| `executer_tache`           | Partie 2 : `ExitStack` combine le log et la connexion                  |
| `tache_avec_erreur`        | Partie 3 : erreur dans le bloc, les deux ressources sont fermées       |
| `executer_sur_plusieurs`   | Extension : plusieurs connexions ouvertes ensemble                     |

Les ressources sont fermées dans l'ordre inverse de leur ouverture. Les
gestionnaires ne masquent jamais l'exception (`__exit__` retourne `False`).

### Extensions réalisées

1. Classe `Logger` dédiée à la journalisation (séparation des responsabilités).
2. Timestamp généré automatiquement pour chaque message.
3. Simulation de plusieurs connexions avec `ExitStack` (ouverture séquentielle ;
   la gestion parallèle réelle n'est pas simulée).

### Exécution

```
python connexion.py
```

```
[2025-06-17 14:30:12.123456] Connexion à Serveur X établie.
[2025-06-17 14:30:12.123789] Déconnexion de Serveur X.
[2025-06-17 14:30:12.124000] Connexion à Base Y établie.
[2025-06-17 14:30:12.124200] Déconnexion de Base Y.
Erreur détectée : RuntimeError — Erreur de traitement
Erreur interceptée : Erreur de traitement
```

Les dates changent à chaque exécution.

## Exercice 3 : BatchProcessor

**Fichiers :** `batch_processor.py`, `test_batch_processor.py`

### Format du CSV

Séparateur `;`, une opération par ligne : `operation;valeur`.

```
doubler;5
carre;4

negatif;7.5
```

Opérations disponibles : `doubler`, `carre`, `negatif`. Les lignes vides sont
ignorées.

### Conception

- `BatchProcessor(chemin_csv, chemin_journal="journal.log")` est un gestionnaire
  de contexte (`__enter__` et `__exit__`) qui ouvre le CSV et le journal avec
  `ExitStack`. Si l'ouverture du second fichier échoue, le premier est fermé.
- `traiter()` traite chaque ligne et retourne la description des résultats.
- Le journal (mode ajout) contient le début et la fin du lot, ainsi que le début
  et la fin de chaque ligne. Une erreur est tracée par `Échec ligne N` et
  `Lot interrompu`.
- `BatchProcessorError` regroupe les erreurs d'ouverture, de lecture (`OSError`,
  `csv.Error`, `UnicodeDecodeError`), d'écriture du journal et de traitement
  d'une ligne.
- Les deux fichiers sont fermés quoi qu'il arrive. L'exception éventuelle du
  bloc `with` est propagée.
- Seuls `csv`, `contextlib` et `datetime` sont utilisés dans le module.

| Cas                                                    | Résultat                                          |
|--------------------------------------------------------|---------------------------------------------------|
| CSV introuvable ou illisible                           | `BatchProcessorError`, aucun journal créé         |
| Journal inaccessible                                   | `BatchProcessorError`, CSV refermé                |
| Mauvais nombre de colonnes, opération inconnue, valeur non numérique, dépassement | `BatchProcessorError`, lot interrompu et journalisé |
| `traiter()` appelée hors d'un bloc `with`              | `BatchProcessorError`                             |

### Exécution

```
python batch_processor.py                         # operations.csv, journal.log
python batch_processor.py autre.csv autre.log
```

```
doubler(5) = 10
carre(4) = 16
negatif(7.5) = -7.5
3 opération(s) traitée(s).
```

Le programme retourne 0 en cas de succès et 1 en cas d'erreur.

## Tests

| Exercice | Commande                                      |
|----------|-----------------------------------------------|
| 1        | `python -m unittest test_contexte -v`         |
| 2        | `python -m unittest test_connexion -v`        |
| 3        | `python -m unittest test_batch_processor -v`  |

Tous les tests d'un coup : `python -m unittest discover -p "test*.py" -v`

Les tests utilisent des dossiers temporaires et figent l'heure
(`unittest.mock.patch`). Ils couvrent : les cas nominaux, le nettoyage après
exception, la propagation ou l'absorption des erreurs, la fermeture effective de
chaque fichier (vérifiée avec un « espion » sur `open`), l'ordre de fermeture
des ressources, le contenu exact des journaux et les cas d'erreur de lecture et
d'écriture.

## Choix de conception

- Les noms de classes et de méthodes de l'énoncé sont conservés.
- Les gestionnaires ne masquent jamais une exception, sauf demande explicite
  (`ignorer`).
- `ExitStack` garantit la fermeture de toutes les ressources déjà ouvertes si
  une ouverture échoue.
- Les dates changent à chaque exécution ; les tests les figent pour comparer les
  sorties exactes.
