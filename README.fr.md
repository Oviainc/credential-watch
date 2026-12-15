# Credential Watch : Identifiants Fuités Veillés

![Credential Watch](docs/banner.svg)

Une veille des identifiants fuités et un registre de
relance des réinitialisations pour les entreprises
(idée no 52 du programme d'idées de revenus d'OVIA). Les
boîtes aux lettres des employés et des dirigeants
apparaissent dans des brèches de tiers et des listes
combinées, les assureurs et les clients d'entreprise
demandent maintenant comment les identifiants fuités sont
surveillés, et dans la plupart des entreprises la réponse
honnête est que personne ne les surveille. La veille
conserve chaque adresse inscrite dans un seul registre
vivant, la compare aux exportations de corpus de brèches,
ouvre un dossier d'exposition le jour où une
correspondance arrive, et relance la réinitialisation
jusqu'à ce qu'une réinitialisation du mot de passe et un
nouveau second facteur soient tous les deux confirmés.
Les artefacts dont le travail a besoin sont un
**registre daté** par entreprise (adresses sous veille,
expositions ouvertes et fermées, réinitialisations
confirmées, jours pendant lesquels chaque exposition est
restée ouverte, adresses d'anciens employés encore en
circulation) et un **brouillon de liste de relance des
réinitialisations**, une entrée par exposition ouverte,
prêt pour une seule approbation humaine.

Bibliothèque standard de Python seulement. Local
uniquement : des fichiers entrent, des fichiers sortent,
rien n'est envoyé nulle part et aucun flux de fuites
n'est appelé.

## Discipline de sécurité

Le format du corpus transporte **les types d'identifiants
seulement, jamais les valeurs d'identifiants**. Une ligne
de corpus nomme l'adresse, la source, la date de première
observation, et le genre d'identifiant exposé (password,
password_hash, token, other). Elle ne transporte jamais
un mot de passe, et elle ne transporte jamais un hachage
d'un mot de passe réel. Le chargeur fait respecter la
règle : un fichier de corpus avec une colonne nommée
comme une valeur d'identifiant (password, passwd,
plaintext, cleartext, secret, hash et leurs proches) est
refusé en entier, la colonne et la raison étant nommées
dans l'erreur. L'outil ne conserve, n'imprime et ne
transmet jamais aucune valeur d'identifiant : aucune n'y
entre jamais.

## Ce que la veille calcule

| Sortie | Règle |
|---|---|
| Correspondance | Une entrée de corpus correspond à une adresse de la liste de veille quand les adresses normalisées sont égales (espaces retirés, minuscules) |
| Fusion des doublons | La même adresse dans la même source avec la même date de première observation compte une fois; les lignes fusionnées unissent leurs types d'identifiants |
| Dossier d'exposition | Un par adresse appariée : sources, première observation la plus ancienne, types d'identifiants exposés |
| Escalade | Une adresse exposée dans plus d'une source est signalée comme escaladée |
| Liste des anciens employés | Les expositions sur des adresses au statut `former` sont listées pour la fermeture du compte lui-même |
| Fermeture | Une exposition se ferme seulement quand le fichier des réinitialisations confirme à la fois une réinitialisation du mot de passe et un nouveau second facteur; la date de fermeture est la confirmation la plus tardive |
| Jours ouverte | Aujourd'hui moins la première observation tant qu'elle est ouverte; date de fermeture moins première observation une fois fermée |
| Étape de relance | Comptée à partir de la première observation : étape 1 alerte (jour 0 à 2), étape 2 relance (3 à 6), étape 3 escalade (7 à 13), étape 4 critique (14 et plus) |

Notes de discipline, documentées dans le code : un
dossier d'exposition par adresse, de sorte qu'une adresse
n'est jamais relancée deux fois pour le même ensemble de
fuites. Une réinitialisation sans le second facteur est
enregistrée et comptée, et l'exposition reste ouverte :
une demi-fermeture n'est pas une fermeture. Les entrées
de corpus qui ne correspondent à aucune adresse de la
liste de veille n'ouvrent rien et sont comptées comme non
appariées, de sorte qu'un corpus plein d'étrangers produit
un registre propre, et non du bruit. Un statut de liste de
veille hors de la liste documentée (active, former) n'est
jamais deviné : l'adresse reste sous veille et continue
d'être appariée, elle est comptée ni active ni ancienne,
et le registre la nomme comme non reconnue. Une entrée de
corpus sans date lisible ouvre tout de même une
exposition; sa première observation et ses jours ouverte
se lisent inconnus et son étape est l'étape d'alerte.

## Format d'entrée

CSV de liste de veille avec une ligne d'en-tête. Colonnes
requises :

```
address, firm, person_name, role, status, enrolled_date
```

- `address` : l'adresse courriel sous veille
- `firm` : l'entreprise à laquelle l'adresse appartient;
  les lignes sont groupées par elle, de sorte qu'un seul
  fichier peut porter plusieurs entreprises
- `person_name`, `role` : tels qu'écrits dans la source
- `status` : `active` ou `former`
- `enrolled_date` : AAAA-MM-JJ; peut être en blanc

CSV de corpus, un fichier par exportation de source de
brèche, plusieurs fichiers en une exécution. Colonnes
requises :

```
address, source, first_seen_date, credential_type
```

- `credential_type` : `password`, `password_hash`, `token`
  ou `other`, le genre exposé, jamais une valeur (voir la
  discipline de sécurité ci-dessus)

CSV des réinitialisations. Colonnes requises :

```
address, reset_confirmed_date, second_factor_confirmed_date
```

L'une ou l'autre date peut être en blanc; en blanc veut
dire que la confirmation n'est pas arrivée. Plusieurs
lignes pour une adresse fusionnent, en gardant la date la
plus ancienne de chaque genre.

## Exécution

```
python -m credential_watch samples/watchlist-sample.csv --corpus samples/corpus-sample.csv --resets samples/resets-sample.csv --out out --today 2026-12-14
python -m unittest discover -s tests -v
```

`--corpus` accepte plusieurs fichiers. `--resets` peut
être omis, auquel cas rien ne se ferme et chaque
réinitialisation se lit non confirmée. `--today` fixe la
date à laquelle les comptes de jours ouverte et les
étapes de relance sont mesurés (par défaut : la date
réelle du jour). Par entreprise, l'exécution écrit
`register-<firm>-<date>.md`, `register-<firm>-<date>.json`
et `chase-<firm>-<date>.md` dans le répertoire de sortie,
et imprime une ligne de corpus plus une ligne de résumé
par entreprise.

Les données d'exemple sont fictives d'un bout à l'autre :
deux entreprises, dix adresses sous veille, trois sources
de brèches fictives, construites pour exercer chaque règle
(une escalade multi-source à la frontière critique, une
réinitialisation confirmée avec le second facteur encore
en attente, une fermeture propre, deux adresses d'anciens
employés encore en circulation, et deux entrées de corpus
sur aucune liste de veille).

## Limites honnêtes

- Fichiers de corpus locaux seulement. Aucun flux de
  fuites en direct, aucune base de données de brèches et
  aucun service de surveillance n'est connecté dans cette
  version : le corpus arrive sous forme d'exportations
  enregistrées en CSV, et la veille n'est aussi à jour que
  l'exportation la plus récente qui lui est remise.
- L'appariement tourne en Python sur les fichiers locaux
  dans cette version. Un apparieur Rust à haut débit est
  la couche d'échelle nommée pour les corpus à l'échelle
  des listes combinées; il ne fait pas partie de cette
  construction, et rien ici ne revendique son débit.
- Les alertes et les listes de relance sont des
  brouillons. Un humain approuve chaque relance avant que
  quoi que ce soit parte, et le libellé suggéré en EN, FR
  et ES est un texte de départ pour la voix propre de
  l'entreprise, et non un message envoyé.
- Le registre lit les fichiers qui lui sont donnés. Une
  adresse absente de la liste de veille n'est pas
  surveillée; une source absente des exportations de
  corpus ne peut pas ouvrir une exposition; une
  confirmation absente du fichier des réinitialisations
  laisse l'exposition ouverte.
- L'appariement se fait par adresse normalisée exacte.
  Les alias, l'adressage avec plus, les boîtes attrape-tout
  et les domaines sosies ne sont pas résolus dans cette
  version.
- La politique de mots de passe, les décisions de compte
  et les décisions de personnel restent à l'entreprise,
  jamais au registre. Le registre nomme l'exposition et
  compte les jours; l'entreprise décide ce qui arrive au
  compte.
