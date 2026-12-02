# FiveM Focus Bots
Version: 1.2.0

Scripts simples pour automatiser des actions repetitives dans FiveM.
Compatible avec le serveur: **Diamond City**.

## Apercu rapide

- Lanceur simple avec menu (`run.bat`).
- **FiveClickBot** : interface graphique pour le bot Ctrl+clic generique (`gui.bat`).
- Scripts Python par metier, images dans `assets/items/`.
- Compatible FiveM en fenetre visible, sans modification du jeu.

## 1) Ce qu'il faut avant

- Windows
- FiveM installe et fonctionnel
- Python 3 installe

Si Python n'est pas installe: https://www.python.org/downloads/

## 2) Installation (a faire une seule fois)

Ouvre un terminal dans ce dossier, puis lance:

```powershell
pip install -r requirements.txt
```

Si tu utilises `run.bat`, il peut installer les dependances automatiquement au premier lancement.

## 3) Utilisation (au quotidien)

1. Lance FiveM et place ton personnage au bon endroit.
2. Double-clique sur `run.bat`.
3. Choisis le script dans la liste (tape le numero).
4. Pour arreter un script: `Ctrl + C`.

Astuce: si tu changes `requirements.txt`, supprime le fichier `.deps_installed` pour forcer la reinstallation.

## Scripts disponibles

- `scripts/diamond/atom/recolte-ble.py`
- `scripts/diamond/atom/vente-pain.py`
- `scripts/diamond/ferme-cayo/recolte-pistache.py`
- `scripts/diamond/ferme-cayo/vente-pistache.py`
- `scripts/diamond/ferme-cayo/recolte-menth.py`
- `scripts/diamond/mine/recolte-pierre.py`
- `scripts/diamond/mine/vente-acier.py`
- `scripts/diamond/_generic/ctrl-click-position.py` (voir ci-dessous)

## FiveClickBot : Ctrl+clic sur une case choisie (sans image)

Bot generique qui fait la sequence classique de recolte / vente sur une **case fixe**
de l'inventaire, au lieu de chercher l'item par image :

`X -> Tab -> Ctrl+clic sur la case -> Tab -> E`

### Interface graphique (recommande)

Double-clique sur `gui.bat` (ou `Ctrl+Shift+B` dans VS Code, tache **FiveClickBot**).

1. **Cote et case** : choisis `Gauche · inventaire` ou `Droite · coffre`, puis clique sur la case
   dans la grille 5x5. Si la case tombe a cote (autre resolution), utilise
   **Capturer la position avec la souris** : tu as 5 secondes pour placer la souris sur la case dans FiveM.
2. **Options** : intervalle entre les cycles, Alt+Tab apres chaque cycle, confirmation de vente
   (fleche bas + Entree apres E), blocage souris/clavier pendant la sequence.
3. **Lancer** : **Tester 1 cycle** pour verifier, **Voir la position** (ouvre l'inventaire et place
   la souris sur la case, sans cliquer), puis **Demarrer** / **Arreter**.

Les reglages sont sauvegardes automatiquement dans `%APPDATA%\FiveClickBot\ctrl-click-position.json`
(les memes que l'appli soit lancee depuis le code ou depuis le .exe).
La fenetre se deplace en la tirant par le bandeau du haut.

### Pendant chaque cycle

- Un bip, puis une courte pause avant de passer sur FiveM.
- La souris et le clavier physiques sont **bloques** le temps de la sequence (quelques secondes),
  pour qu'un clic sur un autre ecran ne vole pas le focus a FiveM. Les touches relachees ne sont
  jamais bloquees, le blocage se libere tout seul apres 30 s maximum, et `Ctrl+Alt+Suppr` marche toujours.
  Pas besoin des droits administrateur. Desactivable dans les options.
- Le focus est verifie et retente si FiveM repasse en arriere-plan.
- A la fin (apres l'Alt+Tab), la souris revient exactement a sa position d'avant le cycle.

### Creer le .exe (un seul fichier)

Dans VS Code : *Terminal -> Run Task -> **FiveClickBot: build .exe***
(ou `python tools/build_exe.py`). PyInstaller s'installe tout seul si besoin.

Resultat : `dist/FiveClickBot_<version>_<date>-<heure>.exe` (ex. `FiveClickBot_1.2.0_20261201-0124.exe`),
un seul fichier, sans Python a installer, que tu peux copier ou tu veux. La version se change dans
`lib/app_info.py`. Les captures (`debug/`) sont creees a cote du .exe.

### Version console

`scripts/diamond/_generic/ctrl-click-position.py` (via `run.bat`) pose les memes questions dans le
terminal : cote (`1` gauche / `2` droite), numero de case (1 a 25, de gauche a droite, ligne par ligne,
ou `m` pour capturer avec la souris), intervalle, Alt+Tab, confirmation de vente. Elle partage les
memes reglages que l'interface.

## Organisation des fichiers

- Scripts: `scripts/diamond/...`
- Images d'items: `assets/items/`
- Lancer avec menu: `run.bat` ou `python cli.py`
- Interface FiveClickBot: `gui.bat` ou `python gui.py`
- Code partage: `lib/` (focus fenetre, blocage souris/clavier, clic sur case, reglages)
- Icone de l'appli: `assets/icon/` (regeneree avec `python tools/make_icon.py`)

## Changer la vitesse (optionnel)

Par defaut, les scripts tournent toutes les **155 secondes**.

Pour mettre 150 secondes (PowerShell):

```powershell
$env:FIVEM_BOT_INTERVAL=150
python cli.py
```

Autre option: definir `FIVEM_BOT_PYTHON` pour utiliser un Python specifique.

## En cas de probleme

- Ferme et relance `run.bat`.
- Verifie que FiveM est ouvert et visible a l'ecran.
- Si une image n'est pas reconnue, remplace-la dans `assets/items/`.
- FiveClickBot clique a cote de la case : utilise **Capturer la position avec la souris**.
- Des captures d'ecran des echecs sont enregistrees dans `debug/`.
