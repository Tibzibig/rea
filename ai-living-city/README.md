# AI Living City — Valmont

Jeu de rôle en monde ouvert 3D. Vous arrivez dans Valmont, un quartier où **chaque habitant a sa propre vie** : un nom, un âge, une personnalité, un métier, un logement, un emploi du temps, des amis et des rivaux, et **une mémoire**. Vous pouvez leur parler librement, au clavier. Ils se souviennent de vous et de ce que vous avez fait, et en parlent entre eux.

Tout le contenu est original : ville, personnages, modèles 3D, textures et noms. Le jeu n'utilise aucun code, aucune ressource et aucune marque d'un jeu existant.

## Jouer

1. Installez [Python 3.10 ou plus récent](https://www.python.org/downloads/).
2. Ouvrez un terminal dans ce dossier et lancez :

   ```
   pip install -r requirements.txt
   python tools/download_voices.py
   python main.py
   ```

   La deuxième commande télécharge les voix françaises des habitants (environ 200 Mo, une seule fois). Elle est facultative : sans elle, le jeu fonctionne, mais les habitants ne parlent qu'en texte.

   Pour voir les premiers habitants réalistes, lancez aussi une fois `python tools/build_humans.py` (environ 300 Mo à télécharger, puis une minute de construction). C'est facultatif : sans cette commande, tous les habitants gardent leur apparence simplifiée.

   Vous pouvez aussi demander à votre agent de le faire pour vous.

Par défaut, les habitants répondent avec le **moteur de dialogue local**, qui fonctionne sans Internet. Pour des conversations vraiment libres avec Claude, connectez-vous une fois avec `ant auth login` (ou définissez la variable `ANTHROPIC_API_KEY`), puis relancez le jeu. Le coin supérieur droit de l'écran indique le moteur utilisé.

### Commandes

| Touche | Action |
|---|---|
| ZQSD (AZERTY) / WASD (QWERTY), ou flèches | Se déplacer (les touches suivent leur position physique) |
| Maj | Courir |
| Souris / molette | Tourner la caméra / zoomer |
| E | Parler à quelqu'un, entrer dans un bâtiment. À l'intérieur : acheter, travailler, servir, dormir… |
| R | Interagir avec quelqu'un : saluer, complimenter, offrir 10 €, inviter à prendre un café, demander un conseil, insulter, bousculer |
| 1 à 9 | Choisir une option dans un menu |
| F | Monter dans une voiture ou en descendre. Voler une voiture occupée est un crime. |
| Espace | Freiner (en voiture) |
| Tab | Observer l'habitant le plus proche : identité, humeur, besoins, souvenirs de vous, relation |
| M | Carte du quartier |
| G | Bousculer quelqu'un. Les témoins s'en souviendront et peuvent appeler la police. |
| T | Accélérer le temps (x1, x4, x16) |
| P | Pause |
| F5 / F9 | Sauvegarder / charger |
| F1 | Aide |
| Échap | Fermer une fenêtre, libérer la souris, quitter |

En conversation, tapez votre phrase puis Entrée. Exemples : « Salut, je m'appelle Alex », « Tu fais quoi dans la vie ? », « Où est la clinique ? », « Tu te souviens de moi ? », « Quoi de neuf dans le quartier ? ».

Pour gagner de l'argent, prenez une livraison au **Dépôt Rapide Express**, ou faites-vous embaucher : entrez dans un café, un bar, une supérette, le dépôt ou le garage, appuyez sur E et choisissez « Postuler ». Pendant votre service, les commandes des clients s'affichent en haut à droite : appuyez sur E pour les servir. Pour sortir d'un bâtiment, marchez vers la porte.

Pour dormir, louez un studio dans un immeuble (E devant la porte), puis entrez-y. Si vous êtes recherché, fuyez la police ou payez l'amende au commissariat.

## Premier habitant importé (personnage FBX)

Un habitant de la ville, Florian Duval (30 ans, juriste), a maintenant l'apparence d'un personnage 3D réaliste fourni sous forme de fichier FBX : 1,80 m, veste noire, jean et baskets, avec la texture de couleur et la texture de relief d'origine. Il garde toute sa vie d'habitant : emploi du temps, travail, repas, sommeil chez lui, rencontres, conversations, souvenirs, relations et personnalité. Seule son apparence change.

Il a 16 animations : debout, attente, marche, course, piétinement quand il se tourne sur place (vers la gauche ou la droite), assis sur un banc (en silence ou en parlant), couché, blessé, salut de la main, téléphone à l'oreille, dispute, travail, conversation et coup de poing. Sa tête et ses bras bougent dans chacune d'elles.

Ce personnage n'a ni os pour le visage ni doigts. Son visage ne change donc pas d'expression, sa bouche ne bouge pas quand il parle et ses mains restent ouvertes. Ses émotions ne se voient que par la posture de sa tête et de son corps.

**Pour l'installer** (le fichier du personnage n'est pas inclus dans ce dépôt) :

```
python tools/import_character.py "chemin/vers/le_personnage.fbx"
```

Relancez ensuite le jeu. Vous pouvez aussi demander à votre agent de lancer cette commande pour vous. Le modèle construit va dans `humans/meshy_m/`.

**Pour le voir dans un navigateur**, sans lancer le jeu :

```
python tools/export_viewer.py "chemin/vers/le_personnage.fbx"
```

Cette commande crée `humans/meshy_m/habitant.html`. Ouvrez ce fichier d'un double-clic : vous pouvez tourner autour du personnage, zoomer sur son visage et lancer chacune de ses 16 animations. La page fonctionne sans Internet. La première fois, la commande a besoin de Node.js pour préparer la page.

**Pour se promener dans Valmont et parler aux habitants dans un navigateur** :

```
python tools/export_viewer.py "chemin/vers/le_personnage.fbx" --city
```

Cette commande crée `humans/meshy_m/valmont.html`. Ouvrez-le d'un double-clic, déplacez Florian (ZQSD ou WASD, Maj pour courir), approchez-vous d'un habitant et appuyez sur **E** (ou cliquez sur son nom à droite). La caméra se place près des deux personnages, l'habitant vous regarde et fait des gestes, ses paroles s'affichent en sous-titre et dans une bulle au-dessus de sa tête.

- **Écrire ou parler** : tapez votre phrase puis Entrée, ou cliquez sur « Parler » pour utiliser le micro. Le micro et la voix des habitants marchent dans Chrome ou Edge ; la dictée de Chrome a besoin d'Internet.
- **Réponses** : sans rien régler, les habitants répondent avec un moteur local, sans Internet. Pour qu'ils répondent librement à tout, ouvrez « Réponses libres par IA » et collez une clé API Anthropic. Les appels sont facturés sur votre compte, et la clé reste dans ce navigateur.
- **Mémoire** : chaque habitant retient votre prénom et vos conversations dans ce navigateur. « Tout oublier » efface tout.

Le fichier vient d'un générateur de personnages en ligne (Meshy). Avant de partager ou de vendre le jeu avec ce personnage, vérifiez que votre licence vous y autorise, et que le visage ne ressemble pas à une personne réelle.

Détails techniques : `tools/import_character.py --help` décrit les options (nom, taille, sexe, taille des textures). `python tools/showcase_resident.py dossier_de_sortie` suit cet habitant dans la ville et prend des captures. Avec `--bench`, il mesure le temps d'image.

## Habitants réalistes (prototype)

Les deux prototypes MakeHuman ci-dessous restent disponibles, mais ils sont **désactivés par défaut**. Pour les remettre dans la ville, lancez le jeu avec `LIVINGCITY_HUMANS_ENABLE=proto_f,proto_m`. `LIVINGCITY_PROTO="npc:12:proto_f"` attribue un modèle à un habitant précis.

Deux habitants de la ville, une femme et un homme, ont désormais un vrai corps humain en 3D : visage détaillé, yeux, sourcils, cils et dents, cheveux, vêtements et chaussures texturés. Ils ont un squelette de 163 os et 14 animations : debout, attente, marche, course, assis sur un banc (en silence ou en parlant), couché, blessé, salut de la main, téléphone à l'oreille, dispute, travail, conversation, coup de poing. La vitesse de la marche suit leur vitesse réelle, et le passage d'une animation à l'autre se fait en fondu. Leur visage prend 9 expressions selon leur émotion (neutre, joyeux, amusé, triste, en colère, surpris, effrayé, méfiant, gêné). Ils clignent des yeux, et leur bouche bouge quand ils parlent. Les autres habitants gardent pour l'instant leur apparence simplifiée.

Les modèles sont construits sur votre ordinateur par `python tools/build_humans.py`, à partir des ressources de la communauté MakeHuman, publiées sous licence **CC0** (domaine public) : maillage, morphologies, squelette et unités d'expression du dépôt `makehumancommunity/makehuman`, puis peaux, cheveux, vêtements, yeux et dents du pack « makehuman_system_assets_cc0 ». Ces ressources ne sont pas incluses dans ce dépôt. Les fichiers générés vont dans `humans/`. `python tools/showcase_humans.py dossier_de_sortie` montre ces habitants dans le parc et prend des captures.

## Nouveautés de la version 2

- **Graphismes** : personnages articulés avec visage (yeux, sourcils, bouche, expressions selon l'émotion), coiffures, barbes, lunettes, vestes, jupes et uniformes de police. Six modèles de voitures (berline, citadine, SUV, fourgon, taxi, police avec gyrophare), phares la nuit et feux stop. Façades avec fenêtres encadrées, balcons, vitrines, enseignes et auvents, toits de tuiles. Textures en relief (briques, crépi, béton, asphalte fissuré, pavés). Fenêtres éclairées la nuit, lampadaires qui éclairent la rue, feux tricolores qui changent vraiment de couleur. Caméra par-dessus l'épaule qui suit en douceur.
- **Intérieurs visitables** : cafés, bars, supérettes, bureaux, commissariat, clinique, dépôt, garage, maisons et appartements, avec leur mobilier. Les habitants y travaillent, s'assoient, font leurs courses ou dorment.
- **Habitants** : chacun a une personnalité unique (origine, goûts, souvenir marquant, manière de parler, tic de langage) et des émotions qui changent son visage et ses réponses. Ils se parlent entre eux dans la rue, se disputent parfois (la police intervient), font leur jogging ou s'assoient sur les bancs du parc, et attendent le feu rouge pour traverser.
- **Voix** : chaque habitant parle avec une voix française qui lui est propre (4 voix de base, hauteur et débit propres à chacun), synthétisée sur votre ordinateur, sans Internet.
- **Vie quotidienne** : emplois avec horaires, commandes à servir, salaire, avertissements et licenciement ; location d'un studio, sommeil, repas, changement de tenue ; interactions avec les habitants (compliment, cadeau, invitation au café, conseil…) qui changent leur opinion de vous.
- **Police** : voitures de police avec sirène envoyées quand vous êtes très recherché ; les agents vous suivent dans les bâtiments.

## Ce que contenait la première version

- Un quartier de 5 × 5 pâtés : 96 bâtiments (immeubles, maisons, bureaux, supérettes, cafés, bars, commissariat, clinique, dépôt, garage) autour d'un parc central, avec routes, passages piétons, lampadaires et arbres.
- Un personnage jouable à la 3ᵉ personne : marche, course, caméra libre, collisions, conduite.
- 260 habitants autonomes, simulés en permanence, même loin du joueur.
- Des conversations en langage naturel (Claude, ou le moteur local en secours).
- Une mémoire individuelle, avec oubli et consolidation des souvenirs.
- Des relations (amitié, famille, collègues, rivalités) et une réputation qui se propage par les ragots.
- La circulation : voitures autonomes, priorité aux carrefours, arrêt devant les piétons, véhicules garés.
- La police (témoins, appels, niveau de recherche, poursuite, arrestation, amende), les commerces, les salaires, les livraisons et l'économie.
- Un cycle jour/nuit, la sauvegarde et le chargement, une mini-carte et la grande carte.

## Architecture

### Technologies

| Besoin | Choix | Pourquoi |
|---|---|---|
| Moteur 3D | **Panda3D** (Python, open source, BSD) | Vrai moteur de jeu (rendu OpenGL, scène, entrées, interface). Il s'installe avec `pip` et produit un jeu de bureau Windows, macOS et Linux. |
| Logique | **Python 3** | Même langage pour le client et un futur serveur. La simulation ne dépend pas du moteur 3D. |
| Conversations | **Claude** via le SDK officiel `anthropic` (facultatif) | Dialogues libres, avec une réponse structurée (JSON) qui agit sur le monde. |
| Secours hors ligne | Moteur de dialogue local | Le jeu reste jouable sans clé ni réseau. |
| Tests | `pytest`, plus une partie scriptée avec captures d'écran | Chaque système est vérifié, y compris le jeu 3D complet. |

Tout est procédural : la géométrie et les textures sont générées au lancement. Seuls les habitants réalistes facultatifs utilisent des modèles externes, construits sur votre ordinateur dans `humans/`.

### Structure des fichiers

```
ai-living-city/
├── main.py                     Lancement du jeu
├── requirements.txt
├── livingcity/
│   ├── config.py               Réglages (population, taille, vitesse du temps, IA…)
│   ├── sim/                    SIMULATION — aucune dépendance au rendu (serveur possible)
│   │   ├── world.py            Le monde : niveaux de simulation, police, économie, ragots, commandes joueurs, sauvegarde
│   │   ├── city.py             Génération du quartier, trottoirs, itinéraires piétons, bâtiments, noms de rues
│   │   ├── npc.py              Données d'un habitant et génération de la population
│   │   ├── brain.py            Décisions autonomes (IA par utilité)
│   │   ├── memory.py           Mémoire épisodique, faits appris, oubli et consolidation
│   │   ├── relations.py        Graphe des relations et réputation
│   │   ├── life.py             Vie quotidienne V2 : intérieurs, emplois, logement, interactions, disputes, conversations, voitures de police
│   │   ├── interiors.py        Plans des intérieurs (mobilier, places assises, postes de travail)
│   │   ├── jobs.py             Emplois, horaires, salaires, articles à servir
│   │   ├── traffic.py          Circulation automobile
│   │   ├── clock.py            Horloge du jeu
│   │   └── chatter.py          Répliques d'ambiance (salutations, réactions)
│   ├── ai/                     DIALOGUE
│   │   ├── dialogue.py         Conversations en arrière-plan, application des effets au monde
│   │   ├── claude_engine.py    Fiche du personnage, consignes, schéma de réponse, appel à Claude
│   │   ├── offline.py          Moteur local (compréhension d'intentions et réponses composées)
│   │   ├── npc_talk.py         Conversations entre habitants (Claude ou génération locale)
│   │   └── persona.py          Mise en mots de l'identité, des souvenirs et des lieux
│   └── client/                 JEU 3D (Panda3D)
│       ├── app.py              Boucle de jeu, joueur, conduite, caméra, interactions, jour/nuit
│       ├── city_view.py        Construction 3D du quartier (façades, rues, feux, mobilier urbain)
│       ├── interior_view.py    Construction 3D des intérieurs
│       ├── voice.py            Voix des habitants (Piper) et son 3D
│       ├── actors.py           Personnages articulés et voitures, animation procédurale
│       ├── hud.py              Interface, dialogue, menus, fiche d'un habitant, cartes
│       ├── geom.py             Construction de maillages
│       └── textures.py         Textures procédurales
├── tests/                      Tests de la simulation, de l'IA et du jeu complet
├── tools/autoplay.py           Partie scriptée avec captures d'écran (démonstration et test)
└── tools/download_voices.py    Téléchargement des voix françaises
```

### Le monde ouvert et les niveaux de simulation

`WorldSim` est la seule autorité sur l'état du jeu. **Tous** les habitants sont simulés en permanence, avec la même logique (besoins, décisions, trajets, argent, mémoire). Seule la fréquence de mise à jour varie avec la distance au joueur le plus proche :

| Niveau | Distance | Mise à jour | Particularités |
|---|---|---|---|
| 0, actif | < 70 m | à chaque image | Affichés en 3D, peuvent parler au joueur et réagir à lui |
| 1, proche | < 220 m | 2 fois par seconde | Calcul complet, pas d'affichage |
| 2, lointain | au-delà | par paquets tournants | Coût constant par image, quel que soit le nombre d'habitants |

Chaque mise à jour utilise le temps réellement écoulé depuis la précédente. Un habitant que l'on quitte puis retrouve a donc vraiment continué sa journée. Les mesures des tests le confirment : **3 000 habitants** dans un quartier de 10 × 10 pâtés tiennent dans le budget de 16 ms par image. Le graphe des relations est creux (seules les personnes qui se connaissent sont reliées) et les itinéraires piétons sont mis en cache.

Les habitants marchent sur les trottoirs et traversent aux passages piétons. Ils entrent dans les bâtiments (et disparaissent alors de l'affichage), et se promènent dans le parc.

### Le système d'intelligence artificielle

Trois couches :

1. **Décisions (`brain.py`)** : à la fin de chaque activité, l'habitant note toutes ses options : dormir, travailler, manger au café ou chez lui, faire ses courses, voir des amis au bar, se promener, se reposer. La note dépend de ses besoins (faim, énergie, vie sociale, loisirs), de son argent, de ses horaires, des heures d'ouverture, de sa personnalité et d'une part de hasard. Aucun script fixe : deux habitants semblables divergent vite.
2. **Vie sociale (`world.py`)** : les habitants présents au même endroit se rencontrent. Leurs liens évoluent selon leurs affinités et ils échangent des ragots, ce qui fait circuler la réputation du joueur. Dans la rue, les connaissances se saluent, et les habitants réagissent au joueur selon ce qu'ils savent de lui.
3. **Conversation (`ai/`)** : quand vous parlez à quelqu'un, une fiche est construite à partir de l'état réel du monde : identité, personnalité, activité, humeur, besoins, relation avec vous, souvenirs les plus pertinents, proches et lieux du quartier avec leur direction. Claude répond **dans le rôle**, avec une sortie structurée : la réplique, l'émotion, la variation d'opinion, ce qu'il faut retenir, le prénom appris et une action (partir, appeler la police, indiquer un lieu). Ces effets sont appliqués au monde. La requête part dans un fil d'exécution séparé, donc le jeu ne se fige jamais. Les consignes fixes sont mises en cache, et un modèle de repli prend le relais en cas de refus. Sans Claude, le moteur local comprend les intentions courantes en français et compose ses réponses à partir des mêmes données.

### La mémoire des habitants

Chaque habitant possède sa propre `MemoryStore` :

- des **souvenirs épisodiques** : date, type (rencontre, conversation, aide, crime vu, ragot, résumé…), sujet, texte, importance de 1 à 10, charge émotionnelle et source (vu soi-même, ou raconté par quelqu'un) ;
- des **faits appris**, par exemple le prénom que vous lui avez donné. Un habitant ne connaît votre prénom que si vous le lui avez dit, ou si quelqu'un le lui a répété ;
- un **rappel** qui classe les souvenirs selon leur récence, leur importance, leur pertinence pour la personne et le sujet de la conversation, et leur intensité émotionnelle. Seuls les plus utiles sont fournis au dialogue ;
- un **oubli** : au-delà de la capacité, les souvenirs les moins utiles sont résumés par sujet (« Souvenirs vagues… plutôt mauvais »), puis effacés.

La réputation découle des relations de tous ceux qui vous connaissent, pondérées par leur familiarité avec vous.

### Prêt pour le multijoueur

- Le client ne modifie jamais le monde directement. Toutes les actions passent par `world.command(id_joueur, action, …)` (se déplacer, parler, conduire, acheter, frapper…), un format facile à transmettre sur le réseau.
- Le monde gère déjà plusieurs joueurs (`add_player`). Les niveaux de simulation se calculent par rapport au joueur le plus proche.
- `world.snapshot(id_joueur)` produit l'état visible autour d'un joueur, prêt à diffuser.
- Le dossier `sim/` ne dépend pas de Panda3D : il peut tourner tel quel sur un serveur dédié.

## Réglages

Variables d'environnement facultatives : `LIVINGCITY_POPULATION` (260), `LIVINGCITY_BLOCKS` (5), `LIVINGCITY_CARS` (22), `LIVINGCITY_TIME_SCALE` (20 secondes de jeu par seconde réelle), `LIVINGCITY_SEED`, `LIVINGCITY_PLAYER_NAME`, `LIVINGCITY_SHADOWS=1` (ombres, nécessite une carte graphique), `LIVINGCITY_AI_PROVIDER` (`auto`, `claude` ou `offline`), `LIVINGCITY_AI_MODEL` (`claude-opus-5-5`), `LIVINGCITY_AI_EFFORT` (`low`), `LIVINGCITY_VOICE=0` (couper les voix), `LIVINGCITY_VOICES` (dossier des voix, par défaut `voices/`), `LIVINGCITY_AUDIO=0` (aucune sortie son), `LIVINGCITY_LOWGFX=1` (désactive le relief des textures pour les ordinateurs modestes), `LIVINGCITY_HUMANS` (dossier des habitants réalistes, par défaut `humans/`), `LIVINGCITY_HUMANS3D=0` (garder l'apparence simplifiée pour tous), `LIVINGCITY_PROTO` (choisir quels habitants deviennent réalistes : `npc:12:proto_f,npc:40:proto_m`).

### Voix : provenance et licences

Les voix sont des modèles [Piper](https://github.com/rhasspy/piper) publiés dans le dépôt public `rhasspy/piper-voices`. Elles ne sont pas incluses dans ce dépôt : `tools/download_voices.py` les télécharge avec leur fiche (`MODEL_CARD`), qui précise leur licence. À la date de cette version : `siwis` (CC BY 4.0), `upmc` (CC BY-SA 4.0), `tom` (AGPL v3). Vérifiez ces fiches avant de redistribuer le jeu avec les voix.

## Tests

```
pip install -r requirements.txt
python -m pytest tests/
```

Le test `tests/test_client.py` lance une vraie partie scriptée : arrivée, rencontre, dialogue, fiche, conduite, interactions, conversation entre habitants, gros plan, intérieur du café, embauche et service, sortie par la porte, location et sommeil, voiture de police, carte, nuit, sauvegarde et chargement. Il prend des captures d'écran. Sous Linux sans écran, il utilise `xvfb-run`. Vous pouvez lancer cette démonstration vous-même avec `python tools/autoplay.py dossier_de_sortie`.

`tests/test_humans.py` vérifie les habitants réalistes : le choix des animations, le squelette, les appuis au sol pendant la marche, la position des mains (oreille, au-dessus de la tête) et du bassin (banc), le mouvement de la mâchoire, l'interface du modèle dans le jeu et la démonstration dans le parc. Les tests qui demandent les ressources MakeHuman ou les modèles construits sont ignorés tant que `tools/build_humans.py` n'a pas été lancé.

## Limites connues

- Seuls deux habitants sont réalistes pour l'instant (prototype). Chacun coûte environ 11 ms par image sur un rendu logiciel, sans carte graphique : remplacer les 260 demandera des niveaux de détail (modèle allégé au loin).
- Les animations des habitants réalistes sont calculées par le code sur leur squelette, pas enregistrées en capture de mouvement. Les autres habitants, les bâtiments et les voitures restent stylisés.
- Le moteur local comprend des intentions courantes. Pour des conversations vraiment libres, il faut Claude.
- Chaque bâtiment a une seule pièce visitable ; les étages ne le sont pas.
- Seules les voix sont sonorisées : pas encore de bruitages ni de musique.
- Le multijoueur est prévu dans l'architecture mais pas encore implémenté (pas de couche réseau).
