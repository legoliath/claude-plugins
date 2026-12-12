# Plugins Claude Code de legoliath

Petits plugins pour [Claude Code](https://code.claude.com), presque sans dépendances, nés de
l'usage quotidien. Version anglaise : [README.md](README.md). Les plugins eux-mêmes sont en anglais.

## Installation

Dans Claude Code :

```
/plugin marketplace add legoliath/claude-plugins
/plugin install <nom>@legoliath
```

Par exemple `/plugin install tmux-runner@legoliath`.

## Les plugins

| Plugin | Rôle |
|---|---|
| [tmux-runner](plugins/tmux-runner) | Commandes longues dans des sessions tmux persistantes, en local ou par SSH : lancer, attendre le vrai code de sortie, lire la nouvelle sortie, envoyer des touches, interrompre. Refuse d'écrire dans une session occupée. Commande `tm`. |
| [printable-pdf](plugins/printable-pdf) | PDF prêts à imprimer à partir de HTML, rendus par Chrome sans interface, avec conventions de mise en page, contrôles et aperçus. Commande `html2pdf`. |
| [interview-me](plugins/interview-me) | Sur demande, une entrevue une question à la fois, chacune avec une hypothèse, jusqu'à une intention claire et confirmée. Adapté de addyosmani/agent-skills (MIT). |
| [web-research](plugins/web-research) | Recherche web à plusieurs sources : journal des sources, échelle de lecture quand une page refuse, contrôle des citations avant de répondre. |
| [helper-agents](plugins/helper-agents) | Un sous-agent `researcher` en lecture seule et un sous-agent `executor` pour le travail mécanique précis, sur un modèle moins coûteux. |
| [secret-redactor](plugins/secret-redactor) | Garde : remplace mots de passe, clés d'API, jetons et clés privées dans la sortie de Bash et Read avant que Claude la lise. |
| [secret-guard](plugins/secret-guard) | Garde : refuse les commandes qui afficheraient un secret (vidage du gestionnaire de mots de passe, `echo $TOKEN`, `env` seul, `cat .env`…) et donne la forme sûre. |
| [background-waits](plugins/background-waits) | Garde : passe en arrière-plan les longs `sleep` et les boucles d'attente `until`/`while` au lieu de figer la séance. |
| [proof-before-done](plugins/proof-before-done) | Garde : renvoie une fois la réponse finale qui dit « fait » sans preuve, laisse un point non vérifié, demande la permission pour un travail réversible ou donne une adresse non cliquable. Anglais et français. |

## Prérequis

- Python 3.9 ou plus récent, appelé `python3` par les gardes (bibliothèque standard seulement).
- `tmux` pour tmux-runner ; un accès SSH par clé pour son option `--host`.
- Chrome, Chromium, Edge ou Brave pour printable-pdf. Facultatif : `pypdf` (contrôles),
  `pypdfium2` ou `pdftoppm` (aperçus).

## Licence

[MIT](LICENSE). La compétence interview-me est adaptée d'un travail sous licence MIT d'Addy
Osmani ; voir [son avis](plugins/interview-me/THIRD_PARTY_NOTICES.md).
