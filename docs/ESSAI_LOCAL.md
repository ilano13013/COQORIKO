# Essayer COQORIKO gratuitement sur son ordinateur

Ce guide permet de faire tourner COQORIKO **sur votre propre ordinateur**, sans serveur, sans nom de
domaine et sans abonnement, puis de noter les résultats pour signaler ce qui ne va pas.

> COQORIKO n'est alors visible que par vous (adresse `127.0.0.1`, inaccessible depuis Internet).
> Le robot explore les sites que vous choisissez, en respectant leurs règles (robots.txt) et en
> attendant au moins une seconde entre deux pages d'un même site.

## 1. Prérequis

**Windows** : rien à installer à l'avance. `essai.bat` télécharge et installe Python depuis python.org
s'il manque (gratuit, pour votre compte seulement, sans droits administrateur, signature du fichier
vérifiée). Le zip fourni contient l'interface déjà construite : Node.js n'est pas nécessaire.

**macOS, Linux** : Python 3.11 ou plus récent (<https://www.python.org/downloads/>). Node.js
(<https://nodejs.org/>, version LTS) seulement si le dossier `frontend/dist` est absent, par exemple
avec le zip « Download ZIP » de GitHub.

Place nécessaire : environ 1 Go pour les logiciels, et environ 130 Ko par page explorée
(3 600 pages, réglage par défaut : environ 500 Mo).

## 2. Lancer l'essai

**Windows** : double-cliquez sur `essai.bat`. Si Python manque, il propose de l'installer : appuyez
sur une touche et patientez. (Le message « Python est introuvable… Microsoft Store » obtenu en tapant
`python` dans PowerShell signifie seulement que Python n'est pas encore installé.)

**macOS, Linux** (ou Windows en ligne de commande) : Ouvrez un terminal **dans le dossier de COQORIKO** (Windows : clic droit dans le dossier →
« Ouvrir dans le terminal » ; macOS : Terminal, puis `cd` suivi du dossier glissé dans la fenêtre).

```
python essai.py          (Windows : py essai.py)
```

Au premier lancement, le script installe ce qu'il faut **dans le dossier du projet uniquement**
(quelques minutes), construit l'interface, puis :

1. commence l'exploration des sites listés dans `essai/sites.txt` (300 pages au plus par site) ;
2. ouvre COQORIKO dans votre navigateur (<http://127.0.0.1:8080/>).

Les premiers résultats apparaissent après une minute environ ; l'index s'enrichit ensuite au fil de
l'exploration (comptez 10 à 30 minutes pour le réglage par défaut, selon votre connexion et les
sites qui acceptent les robots). **Pour arrêter : Ctrl+C** dans le terminal.
Au lancement suivant, l'exploration reprend où elle s'était arrêtée.

### Grand index : environ 100 000 pages

**Windows** : double-cliquez sur `essai-100k.bat`. Ailleurs : `python essai.py --sites essai/sites-etendu.txt --grand-index`.

- 216 grands sites français (`essai/sites-etendu.txt` : services publics, savoirs, sciences, villes, santé,
  sport, associations, informatique, **presse**) : jusqu'à 600 pages par site depuis Common Crawl quand
  l'archive en contient, exploration directe par COQORIKOBot sinon (la plupart des journaux refusent
  Common Crawl) ;
- presse : très courts extraits seulement (110 caractères), ni images ni reprise par COQORIKO AI — précaution
  liée au droit voisin des éditeurs (art. L211-3-1 et L218-2 CPI), à faire valider par un juriste ;
- 60 000 pages françaises variées tirées dans FineWeb-2.

Le moteur s'ouvre **tout de suite** : l'import se fait en arrière-plan et les pages apparaissent au fil de
l'eau (progression affichée dans la fenêtre). Prévoir **6 à 8 Go** de disque et **2 à 4 heures** selon la
connexion. Ctrl+C arrête tout ; au lancement suivant, les pages déjà importées sont conservées et l'import
reprend sans les refaire.

Options utiles :

| Commande | Effet |
|---|---|
| `python essai.py --pages-par-site 100` | Essai plus court |
| `python essai.py --pages-par-site 1000` | Index plus riche (les pages déjà vues sont conservées) |
| `python essai.py --import-cc 500` (Windows : `essai.bat --import-cc 500`) | Avant de démarrer, importe jusqu'à 500 pages par site depuis Common Crawl : en quelques minutes au lieu de plusieurs heures (environ 65 Mo par site) |
| `python essai.py --import-fineweb 5000` | Importe 5 000 pages françaises tirées au hasard dans FineWeb-2 (tous sujets ; environ 300 Mo, 15 à 40 minutes) |
| `python essai.py --sans-exploration` | Relancer le moteur sans explorer |
| `python essai.py --port 8090` | Si le port 8080 est déjà pris |

### Common Crawl et Wikipédia

- **Wikipédia** est interrogée en direct pendant la recherche : articles et fiche à droite des résultats,
  sans rien stocker sur le disque.
- **Common Crawl** (<https://commoncrawl.org>) est une archive publique et gratuite du web. Avec
  `--import-cc`, COQORIKO y lit les pages déjà archivées de vos sites (seulement les morceaux utiles, par
  requêtes partielles) au lieu d'attendre son robot (une page par seconde et par site). Chaque page passe par
  le même traitement que l'exploration : le robots.txt *actuel* du site est vérifié en direct, les pages
  `noindex` sont écartées. Les pages importées occupent de la place sur le disque (environ 130 Ko par page).
- **FineWeb-2** (<https://huggingface.co/datasets/HuggingFaceFW/fineweb-2>) rassemble 360 millions de pages
  web en français, tirées de Common Crawl et nettoyées (licence ODC-By 1.0). Avec `--import-fineweb N`,
  COQORIKO tire N pages au hasard (collectées depuis 2022) : utile pour couvrir tous les sujets, mais ce sont
  des pages isolées de sites très divers, sans titre d'origine (il est déduit de l'adresse ou du texte). Le
  robots.txt actuel de chaque site est vérifié : une page refusée n'est pas indexée.

## 3. Choisir les sites

Modifiez `essai/sites.txt` avec un éditeur de texte : **une adresse par ligne**, les lignes qui
commencent par `#` sont ignorées. Un site qui refuse les robots ne sera simplement pas exploré.
Pour repartir de zéro, supprimez le dossier `data/essai`.

## 4. Noter les résultats

Le mode essai ajoute sous chaque résultat : **Bon · Moyen · KO**, avec un commentaire facultatif
(« hors sujet », « page vide », « doublon », « devrait être premier »…). Au-dessus des résultats :

- **« Une page aurait dû apparaître ? »** : collez l'adresse de la page que vous attendiez ;
- **Télécharger** : le *rapport lisible* (`.md`, à lire ou à transmettre) et le *jeu de jugements*
  (`.json`, mesurable avec `coqoriko bench --qrels fichier.json`).

Vos avis restent dans `data/essai` sur votre ordinateur ; rien n'est envoyé ailleurs. Pour faire
corriger ce qui vous semble KO, **transmettez le rapport `.md`** (et si possible le `.json`) : chaque
avis indique la requête, le rang, l'adresse et votre commentaire, ce qui suffit à reproduire le cas.

Conseils pour des avis utiles :
- notez au moins les 5 premiers résultats d'une requête, pas seulement le mauvais ;
- privilégiez les requêtes que vous feriez vraiment, avec vos mots ;
- une requête sans bonne réponse : indiquez la page attendue si vous la connaissez.

## Fermer et relancer

Fermer la fenêtre arrête tout (moteur, robot, imports). Rien n'est perdu : les pages déjà indexées restent
dans `data\essai`. Au lancement suivant :
- le robot reprend sa file d'attente là où il s'était arrêté ;
- les sites Common Crawl déjà importés sont sautés ; un site interrompu est repris (ses pages déjà
  indexées ne sont pas retéléchargées) ;
- FineWeb-2 complète jusqu'à l'objectif (60 000 pages avec `essai-100k.bat`) au lieu d'en ajouter autant.

### Pourquoi c'est long

- **Common Crawl** limite le débit de tous ses utilisateurs : il répond « ralentissez » (503 SlowDown) à
  une partie des demandes, et COQORIKO patiente poliment. Comptez de l'ordre de 1 à 4 pages par seconde.
- **FineWeb-2** est bien plus rapide (les pages arrivent par paquets de 100) ; le temps vient surtout de la
  vérification du robots.txt de chaque site, dont certains sont lents ou n'existent plus.
- Les deux tournent en même temps : l'essentiel des 100 000 pages vient de FineWeb-2.
- `essai-100k.bat` explore aussi la page d'accueil des 10 000 sites les plus connus (moitié en .fr) : les
  recherches par nom de site (« outlook », « leboncoin ») fonctionnent après quelques dizaines de minutes.
- **Une page manque ?** Signalez-la dans le bandeau « Mode essai » : elle part aussitôt dans la file du robot,
  avec la page d'accueil de son site.

## 4 bis. Essayer le « moteur pour votre site »

Pendant que `essai.bat` tourne (laissez sa fenêtre ouverte), double-cliquez sur **`essai-site.bat`**.
Il crée un espace de démonstration limité au site le plus indexé et ouvre sa page de résultats.
Pour un autre site : `essai-site.bat --domaine www.insee.fr` (dans une invite de commandes ouverte dans
le dossier). Sur Linux ou macOS : `.venv/bin/python -m coqoriko espace demo --essai`.

## 5. Limites de l'essai à connaître

- L'index ne contient que les sites que vous avez fait explorer : une requête hors de ces sites ne
  peut rien trouver. Ce n'est pas un défaut du classement.
- La console d'administration (`/console`) demande un compte avec double authentification ; elle
  n'est pas nécessaire pour l'essai.
- Testé sous Linux. Le script est écrit pour Windows et macOS mais n'y a **pas encore été essayé** :
  signalez tout message d'erreur (copie du terminal).
