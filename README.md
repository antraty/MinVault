# 🗄️ MinVault — Stockage objet S3 auto-hébergé, sécurisé et sauvegardé

<p align="center"><img src="docs/branding/banniere-minvault.png" alt="Bannière MinVault" width="100%"></p>
<p align="center"><img src="docs/branding/logo-minvault.png" alt="Logo MinVault" width="110"></p>

> **Projet L2 – Cloud** · Stockage objet compatible S3, versionnage, politiques d'accès, sauvegarde automatique et restauration testée.
> **Technologies :** MinIO · Docker / Docker Compose · restic · rclone · Nginx · Prometheus (+ Grafana)

---

## 📑 Sommaire

1. [Présentation](#1--présentation)
2. [Objectifs](#2--objectifs)
3. [Fonctionnalités](#3--fonctionnalités)
4. [Architecture](#4--architecture)
5. [Comment ça marche](#5--comment-ça-marche)
6. [Structure du dépôt](#6--structure-du-dépôt)
7. [Prérequis](#7--prérequis)
8. [Démarrage rapide](#8--démarrage-rapide)
9. [Configuration](#9--configuration)
10. [Buckets, utilisateurs et politiques d'accès](#10--buckets-utilisateurs-et-politiques-daccès)
11. [Versionnage et cycle de vie](#11--versionnage-et-cycle-de-vie)
12. [Sauvegarde et restauration](#12--sauvegarde-et-restauration)
13. [Supervision (Prometheus / Grafana)](#13--supervision-prometheus--grafana)
14. [Sécurité](#14--sécurité)
15. [Tests](#15--tests)
16. [Documentation de l'API](#16--documentation-de-lapi)
17. [Limites connues et pistes d'amélioration](#17--limites-connues-et-pistes-damélioration)
18. [Livrables du projet](#18--livrables-du-projet)
19. [Équipe, licence, remerciements](#19--équipe-licence-remerciements)

---

## 1. 📖 Présentation

**MinVault** est une plateforme de **stockage objet auto-hébergée**, compatible avec l'API **Amazon S3**, construite autour de **MinIO**.

Le stockage objet est la brique de base du cloud moderne : sauvegardes, fichiers statiques, médias, journaux, jeux de données, artefacts CI/CD… Les offres publiques (AWS S3, Google Cloud Storage, Azure Blob) sont pratiques mais coûteuses, soumises à une dépendance fournisseur (*vendor lock-in*) et parfois incompatibles avec des contraintes de souveraineté des données.

MinVault montre qu'on peut obtenir **le même modèle d'usage** (API S3, buckets, politiques IAM, versionnage) **sur sa propre infrastructure**, avec :

- une **haute disponibilité** (cluster MinIO distribué, *erasure coding*) ;
- un **accès sécurisé** (TLS, utilisateurs, politiques à moindre privilège) ;
- une **protection contre la perte et l'erreur humaine** (versionnage, verrouillage d'objets, sauvegardes planifiées) ;
- une **preuve de résilience** (test de restauration automatisé et documenté) ;
- une **observabilité** (métriques Prometheus, tableaux de bord, alertes).

**Public visé :** étudiants en cloud/DevOps, petites structures, associations, laboratoires, équipes souhaitant un S3 privé.

---

## 2. 🎯 Objectifs

### Objectif général
Mettre en place un stockage compatible S3 auto-hébergé avec politiques d'accès, versionnage et sauvegarde automatique.

### Objectifs spécifiques

| # | Objectif | Critère de réussite |
|---|----------|---------------------|
| O1 | Déployer un cluster MinIO distribué | 4 nœuds en bonne santé, `mc admin info` OK |
| O2 | Exposer le service derrière un reverse proxy TLS | Accès HTTPS via Nginx (API + console) |
| O3 | Sécuriser les buckets | Aucun accès anonyme, utilisateurs séparés, moindre privilège |
| O4 | Activer le versionnage | Une suppression/modification reste récupérable |
| O5 | Automatiser les sauvegardes | Tâche planifiée quotidienne, chiffrée et dédupliquée |
| O6 | Prouver la restauration | Script de test : restauration + vérification d'intégrité (checksum) |
| O7 | Superviser la plateforme | Métriques collectées, dashboard, alertes de base |
| O8 | Documenter et partager | README, veille, article, vidéo, contribution communautaire |

---

## 3. ⚙️ Fonctionnalités

### Stockage
- ✅ API **S3-compatible** (utilisable avec `aws-cli`, `mc`, `boto3`, `rclone`, SDKs…)
- ✅ **Cluster distribué** 4 nœuds avec **erasure coding** (tolérance à la perte de disques/nœuds)
- ✅ **Console web** d'administration MinIO
- ✅ **Chiffrement en transit** (TLS terminé par Nginx)
- ✅ **Chiffrement au repos** (SSE-S3 par défaut sur tous les buckets, forward-only)

### Gouvernance et sécurité
- ✅ **Buckets séparés par usage** (`documents`, `media`, `backups`, `logs`, `backups-immutable`)
- ✅ **Politiques d'accès** JSON (lecture seule, lecture/écriture, administrateur de bucket)
- ✅ **Utilisateurs et groupes** dédiés (pas d'usage du compte root au quotidien)
- ✅ **Versionnage** des objets
- ✅ **Règles de cycle de vie** (expiration des anciennes versions, nettoyage)
- ✅ **Object Lock** (WORM) avec rétention Compliance sur `backups-immutable`
- ✅ **Journal d'audit interne** (`audit-receiver`) pour les événements S3 du cluster et de `minio-backup` (NDJSON, rotation quotidienne gzip, 90 jours, plafond 1 GiB)
- ✅ **Huit comptes de service** : six comptes de base sur le cluster principal, plus `backup-writer` et `backup-pruner` sur `minio-backup`
- ✅ **Rotation des six credentials de base** via `./scripts/rotate-credential.sh <compte>` (mise à jour atomique de `.env` ; les deux identités de sauvegarde sont hors de ce script)

### Sauvegarde et restauration
- ✅ **Sauvegarde planifiée** (cron/systemd timer) avec **restic** (chiffrée, dédupliquée, incrémentale)
- ✅ **rclone** pour la synchronisation vers un second site/stockage (autre MinIO, disque, cloud)
- ✅ **Politique de rétention isolée** (`backup-prune`, `--keep-daily 7 --keep-weekly 4 --keep-monthly 6`)
- ✅ **Vérification d'intégrité** (`restic check`)
- ✅ **Test de restauration automatisé** avec comparaison de checksums, mesures RTO/RPO et statut PASS/FAIL persistant

### Observabilité
- ✅ **Métriques Prometheus** (santé du cluster, capacité, requêtes, latence)
- ✅ **Dashboard Grafana** provisionné automatiquement
- ✅ **Alertes Prometheus via Alertmanager 0.28.1** (nœud hors ligne, capacité faible, sauvegarde ou test de restauration ancien/en échec)
- ⚠️ Alertmanager n'a qu'un récepteur local : aucun envoi e-mail, webhook ou Telegram n'est configuré

---

## 4. 🏗️ Architecture

![Schéma d'architecture MinVault](docs/architecture.png)

```
                         ┌──────────────────────────────┐
   Clients S3  ─────────▶│  Nginx (reverse proxy, TLS)  │
 (mc, aws-cli, apps)     │   :443 → API (9000) / UI     │
                         └──────────────┬───────────────┘
                                        │ load balancing
              ┌─────────────┬───────────┴───┬─────────────┐
              ▼             ▼               ▼             ▼
         ┌────────┐    ┌────────┐      ┌────────┐    ┌────────┐
         │ minio1 │◀──▶│ minio2 │◀────▶│ minio3 │◀──▶│ minio4 │   Cluster distribué
         └───┬────┘    └───┬────┘      └───┬────┘    └───┬────┘   (erasure coding)
             │ vol          │ vol           │ vol         │ vol
             ▼              ▼               ▼             ▼
          data1          data2           data3         data4

   ┌──────────────────┐   métriques    ┌──────────────┐
   │   Prometheus     │◀───────────────│  /minio/v2/  │
   │  (+ Alertmanager │                │   metrics    │
   │   + Grafana)     │                └──────────────┘
   └──────────────────┘

   ┌──────────────────────────────────────────────────────────┐
   │ Conteneur "backup" (planifié)                            │
   │   rclone  : lit le cluster via S3 ─▶ staging              │
   │   restic  : snapshot chiffré/dédupliqué                   │
   │             ─▶ dépôt distant (2e MinIO "minio-backup"     │
   │                ou disque externe / autre site)            │
   └──────────────────────────────────────────────────────────┘
```

### Composants

| Composant | Rôle |
|-----------|------|
| **MinIO (×4)** | Stockage objet distribué, API S3, console |
| **Nginx** | Reverse proxy, terminaison TLS, répartition de charge, limitation de débit |
| **minio-backup** | Instance MinIO indépendante servant de cible de sauvegarde ; en développement, elle partage le même hôte que le cluster |
| **audit-receiver** | Récepteur interne d'audit S3 (NDJSON sur volume persistant, rotation gzip, métriques Prometheus) |
| **restic** | Sauvegarde chiffrée, dédupliquée, avec snapshots et rétention |
| **rclone** | Accès/synchronisation S3, copie vers cibles externes |
| **Prometheus** | Collecte des métriques et évaluation des règles d'alerte |
| **Grafana** *(opt.)* | Visualisation |
| **mc (MinIO Client)** | Provisioning : buckets, utilisateurs, politiques, versionnage |

---

## 5. 🔍 Comment ça marche

### 5.1 Le cluster MinIO
MinIO est lancé en mode **distribué** : 4 conteneurs, chacun avec un volume. Les objets sont découpés en blocs de **données + parité** (*erasure coding*). Avec 4 disques, MinIO tolère la perte de plusieurs disques sans perdre de données (par défaut parité `EC:2` pour 4 disques : lecture possible avec 2 disques perdus, écriture avec 1 perdu selon la configuration du quorum).

### 5.2 Le point d'entrée Nginx
Les clients ne parlent jamais directement aux nœuds. **Nginx** reçoit les requêtes en HTTPS, les répartit entre les nœuds et protège l'accès (en-têtes, taille max d'upload, limitation de débit). La console web est exposée sur un sous-domaine ou un chemin séparé.

### 5.3 Le contrôle d'accès
Chaque application/personne possède un **utilisateur** MinIO auquel est attachée une **politique** (JSON, syntaxe IAM-like). Exemple : `app-media` peut lire/écrire dans `media` uniquement ; `auditeur` peut seulement lire `logs`. Aucun bucket n'est public.

### 5.4 Le versionnage
Quand le versionnage est activé, écraser ou supprimer un objet ne le détruit pas : MinIO conserve les versions précédentes (une suppression crée un *delete marker*). On peut **restaurer une ancienne version** ou annuler une suppression. Les règles de cycle de vie purgent les vieilles versions pour maîtriser l'espace.

### 5.5 La sauvegarde
Le versionnage protège des erreurs humaines **mais pas** d'une panne globale (incendie, corruption, ransomware, compromission du cluster). La sauvegarde ajoute donc une **copie indépendante** :

1. Une tâche planifiée démarre le conteneur `backup`.
2. **rclone** synchronise les buckets à protéger vers une zone de staging.
3. **restic** crée un **snapshot** chiffré et dédupliqué dans le dépôt cible (second MinIO ou autre).
4. Le service séparé `backup-prune` applique la **rétention** (`forget --prune`).
5. `restic check` vérifie l'intégrité ; un résultat est journalisé et exposé en métrique (succès/échec, durée, taille).

### 5.6 La restauration (preuve de résilience)
Le script `restore-test.sh` :
1. crée des fichiers témoins à chemin unique et enregistre leurs checksums (SHA-256) ;
2. lance une sauvegarde ;
3. supprime ces seuls fichiers témoins de Site A ;
4. restaure uniquement les témoins avec `restic restore --include` ;
5. compare les checksums et affiche **PASS / FAIL**. Le RTO chronomètre uniquement la commande de restauration; le RPO est la fenêtre configurée par `BACKUP_RPO_SECONDS` (86 400 s avec la sauvegarde quotidienne `0 2 * * *`), pas la durée d’un backup.

Le test est planifié le dimanche à 03:00 (`RESTORE_TEST_CRON`), après la sauvegarde quotidienne. Ses métriques de succès, RTO, RPO et dernier succès sont exposées par `backup-exporter`; Prometheus alerte sur un échec ou une absence de test réussi depuis 8 jours. Les témoins sont nettoyés sur Site A et exclus du miroir. Les témoins WORM écrits par d'anciennes exécutions restent verrouillés jusqu'à la fin de leur rétention.

### 5.7 La supervision
MinIO expose ses métriques sur `/minio/v2/metrics/cluster`. Prometheus les collecte depuis les quatre nœuds ; des règles d’alerte signalent : nœud injoignable, capacité libre inférieure à 20 %, dernière sauvegarde échouée ou sauvegarde absente depuis plus de 26 h.

La stack de supervision est démarrée avec `docker compose up -d alertmanager prometheus grafana backup-exporter`. Prometheus transmet ses alertes à Alertmanager; son récepteur actuel est local uniquement, donc les notifications externes nécessitent une configuration opérateur. Grafana provisionne automatiquement la datasource Prometheus et le dashboard **MinVault Overview**.

| Service | URL par défaut | Rôle |
|---------|----------------|------|
| Prometheus | `http://localhost:9090` | métriques, règles et alertes |
| Alertmanager | `http://localhost:9093` | réception et regroupement local des alertes |
| Grafana | `http://localhost:3000` | dashboard et état opérationnel |
| backup-exporter | réseau Docker `:9101/metrics` | expose le statut de sauvegarde |

Le mot de passe administrateur Grafana est défini par `GRAFANA_ADMIN_PASSWORD` dans `.env` et n’est jamais commité.

---

## 6. 📂 Structure du dépôt

```
minvault/
├── README.md
├── TODO.md
├── ROADMAP.md
├── .env.example                 # Variables (jamais de vrais secrets dans Git)
├── .gitignore
├── docker-compose.yml           # Cluster MinIO + Nginx + Prometheus + Grafana + backup
├── nginx/
│   └── nginx.conf
├── minio/
│   ├── policies/                # Politiques JSON
│   ├── service-accounts.sh      # Six comptes de service du cluster principal
│   └── init.sh                  # Buckets, comptes, politiques, versionnage et SSE-S3
├── audit/
│   ├── Dockerfile               # Récepteur interne d'audit S3
│   └── receiver.py              # Persistance NDJSON, rotation gzip, métriques Prometheus
├── backup/
│   ├── Dockerfile               # Image restic + rclone + cron
│   ├── backup.sh                # Écriture quotidienne et vérification restic
│   ├── prune.sh                 # Rétention isolée avec backup-pruner
│   ├── mirror.sh                # Copie miroir non destructive
│   ├── restore.sh               # Restauration manuelle
│   ├── restore-test.sh          # Test de restauration automatisé
│   └── crontab                  # Sauvegarde et test de restauration planifiés
├── monitoring/
│   ├── prometheus.yml
│   ├── alerts.yml
│   ├── alertmanager.yml         # Récepteur local, sans notification externe
│   ├── backup-exporter/
│   └── grafana/                 # Dashboards provisionnés
├── scripts/
│   ├── install-mc.sh            # mc épinglé et vérifié par SHA-256
│   ├── rotate-credential.sh     # Rotation en place d'un credential de service
│   ├── lib-backup-mc.sh
│   └── smoke-test.sh
├── tests/                       # Tests Bash et unitaires Python
├── api/
│   ├── openapi.yaml             # Contrat OpenAPI du portail FastAPI (exporté)
│   └── portal/                  # Service applicatif FastAPI (v1.3)
├── docs/
│   ├── adr/                     # Décisions d'architecture
│   ├── branding/                # Logo, bannière et mini-charte
│   ├── architecture.png         # Schéma d'architecture
│   ├── Fiche_Veille_Technologique_MinVault_Groupe_9_Final.pdf
│   ├── openapi-s3.yaml          # Documentation OpenAPI (S3 + endpoints MinIO)
│   ├── rapport-suivi-avancement.pdf
│   ├── veille-technologique.md  # Source de la fiche de veille
│   ├── article-minvault.md      # Brouillon d'article
│   ├── contribution-communautaire.md # Réponse préparée, non publiée
│   └── video/                   # Vidéo de démo et tutoriel
└── .github/workflows/           # CI, sécurité et workflows de validation
```

---

## 7. 🧰 Prérequis

- Linux / macOS / Windows (WSL2) avec **Docker ≥ 24** et **Docker Compose v2**
- ≥ 4 Go de RAM, ≥ 20 Go d'espace disque libre
- `git`, `curl`, `openssl` et le client MinIO **mc** dans le `PATH` de l'hôte
- *(Optionnel)* `aws-cli` pour tester l'API S3

---

## 8. 🚀 Démarrage rapide

### Parcours utilisateur (première installation)

Après avoir installé Docker Desktop ou Docker Engine avec Docker Compose v2,
`openssl` et le client MinIO `mc`, clonez le dépôt puis lancez une seule
commande à sa racine :

```bash
git clone https://github.com/antraty/MinVault.git
cd MinVault
./minvault install
```

L’assistant crée `.env` s’il n’existe pas, génère les secrets manquants, crée le
certificat local, démarre les services, initialise MinIO et affiche l’adresse
du portail ainsi que son identifiant et son mot de passe. Docker doit être
démarré avant la commande. Les secrets restent dans `.env`, fichier ignoré par
Git : conservez une copie protégée, notamment de la clé SSE et du mot de passe
Restic.

Les commandes d’usage courant sont :

```bash
./minvault start
./minvault stop
./minvault status
./minvault mirror
./minvault mirror-run
./minvault mirror-status
```

`stop` conserve les données. N’utilisez `make clean` que si vous voulez aussi
supprimer les volumes de données Docker.

Pour configurer un miroir sur un deuxième ordinateur, lancez `./minvault mirror`
et choisissez « 2ᵉ PC ». L’assistant prépare le paquet de configuration du PC 2
et configure le service de copie du PC 1. Copiez `site-b-bundle.tar.gz` vers le
PC 2, démarrez-y MinIO selon les instructions affichées, puis lancez
`./minvault mirror-run` sur le PC 1. Le PC 2 doit être joignable sur le réseau
local ou un VPN ; n’exposez pas son port S3 directement à Internet.

### Parcours développeur

```bash
# Préparer l'environnement sans afficher ni commiter les secrets
make env                         # crée .env uniquement s'il n'existe pas
make check-env                   # vérifie les noms et les placeholders

# 3. Installer mc depuis la documentation officielle :
#    https://min.io/docs/minio/linux/reference/minio-mc.html

# Démarrer la pile
make up

# Créer les buckets, utilisateurs et politiques
make init

# 6. Vérifier le déploiement complet
make test
```

make env ne remplace jamais un .env existant et ne révèle aucune valeur
secrète. Si la vérification échoue, complétez uniquement les variables
indiquées à partir de .env.example, puis relancez make check-env. Les cibles
make up et make test refusent de continuer tant que l'environnement n'est pas
complet.

Le premier démarrage requiert `mc` sur l'hôte (commande `mc`, version récente) et Docker Compose v2.
Les variables de `.env` configurent les conteneurs; le fichier `.env` est ignoré par Git et ne doit pas être partagé.

**Accès locaux par défaut** (certificat de développement auto-signé) :

| Service | URL |
|---------|-----|
| API S3 | `https://s3.localhost:8443` |
| Console MinIO | `https://console.localhost:8443` |
| Prometheus | `http://localhost:9090` |
| Grafana | `http://localhost:3000` |

L'URL de l'API S3 n'est pas une page web; un accès sans authentification à `/` peut répondre `403 AccessDenied`.
Ouvrir la console dans un navigateur affiche un avertissement TLS attendu en développement.

---

## 9. 🔧 Configuration

Le détail des variables requises (identifiants MinIO, comptes applicatifs, RESTIC, ports et supervision) se trouve dans le fichier [`.env.example`](.env.example). Remplacez toutes les valeurs `CHANGER_` avant le démarrage; les images externes sont référencées par digest dans Compose et les Dockerfiles, tandis que les images locales utilisent des tags de projet et des images de base épinglées. La variable `MINIO_KMS_SECRET_KEY` est obligatoire : elle porte la clé maître du chiffrement au repos, ne se rotate pas, et sa perte rend les objets chiffrés indéchiffrables (voir `docs/adr/0001`).

---

## 10. 🔐 Buckets, utilisateurs et politiques d'accès

### Buckets prévus

| Bucket | Usage | Versionnage | Accès |
|--------|-------|-------------|-------|
| `documents` | Fichiers métier | ✅ | RW pour `app-docs`, R pour `auditeur` |
| `media` | Images/vidéos | ✅ | RW pour `app-media` |
| `logs` | Journaux applicatifs | ✅ (rétention courte) | W pour `app-*`, R pour `auditeur` |
| `backups` | Anciennes exports / copies | ✅ | RW réservé |
| `backups-immutable` | Copies immuables | ✅ Object Lock Compliance | Lecture/écriture sans droit de suppression pour `backup-agent` |

### Exemple de politique (lecture/écriture sur un seul bucket)

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:ListBucket"],
      "Resource": ["arn:aws:s3:::media"]
    },
    {
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
      "Resource": ["arn:aws:s3:::media/*"]
    }
  ]
}
```

### Commandes d'initialisation (`minio/init.sh`)

```bash
mc --insecure alias set vault https://s3.localhost:8443 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"

# Buckets + versionnage
for b in documents media logs backups; do
  mc mb --ignore-existing vault/$b
  mc version enable vault/$b
done

# Politique + utilisateur
mc admin policy create vault rw-media /policies/rw-media.json
mc admin user add vault app-media "$APP_MEDIA_SECRET"
mc admin policy attach vault rw-media --user app-media

# Vérifier qu'aucun accès anonyme n'est autorisé
mc anonymous set none vault/media
```

> La syntaxe de `mc` a évolué entre versions (ex. `mc admin policy add` → `mc admin policy create`). Vérifiez avec `mc admin policy --help` sur votre version.

---

## 11. 🕘 Versionnage et cycle de vie

```bash
# Activer / vérifier
mc version enable vault/documents
mc version info vault/documents

# Voir les versions d'un objet
mc ls --versions vault/documents/rapport.pdf

# Restaurer une ancienne version (copie de la version choisie)
mc cp --version-id <ID> vault/documents/rapport.pdf vault/documents/rapport.pdf

# Règle de cycle de vie : supprimer les versions non courantes après 30 jours
mc ilm rule add vault/documents --noncurrent-expire-days 30
```

**Scénario de démonstration :** upload → modification → suppression accidentelle → récupération de la version précédente.

---

## 12. 💾 Sauvegarde et restauration

### Stratégie 3-2-1 (adaptée)
- **3** copies des données : cluster principal + sauvegarde + (option) copie externe
- **2** supports différents : cluster MinIO + dépôt restic sur autre instance/disque
- **1** copie hors site : miroir `rclone` non destructif vers Site B ou un S3 externe (Backblaze B2, Wasabi) — voir ci-dessous. `minio-backup` seul reste sur le même hôte et ne suffit pas à lui seul à satisfaire le « 1 ».

### Réplication miroir hors site (v1.2)

`backup/mirror.sh` copie de façon **non destructive** (`rclone copy`, jamais `sync`) les buckets `documents`, `media` et `logs` vers une cible S3 configurée : une suppression sur Site A n'est jamais propagée. Le script s'exécute à la fin de chaque sauvegarde réussie, peut être lancé à la demande, et expose `minvault_mirror_success`, `minvault_mirror_last_success_timestamp_seconds` et `minvault_mirror_duration_seconds` via `backup-exporter`. Les variables `MIRROR_*` sont décrites dans `.env.example`; les choix de sécurité associés sont documentés dans `docs/adr/`.

### Flux de sauvegarde (`backup/backup.sh` — principe)

```bash
#!/usr/bin/env bash
set -euo pipefail

STAGING=/staging
rclone sync vault:documents "$STAGING/documents" --fast-list --checksum
rclone sync vault:media     "$STAGING/media"     --fast-list --checksum

restic snapshots >/dev/null 2>&1 || restic init
restic backup "$STAGING" --tag minvault --host minvault
restic check
```

Le conteneur quotidien utilise `backup-writer`; la rétention `restic forget --prune` est exécutée séparément par `backup-prune` avec `backup-pruner`.

### Planification
Dans le conteneur `backup`, `cron` exécute `backup.sh` selon `BACKUP_CRON` (par défaut : tous les jours à 02:00). Les sorties sont journalisées dans `/var/log/backup.log` et le statut est exposé à Prometheus (via fichier texte `node_exporter` textfile ou *Pushgateway*).

### Restauration

```bash
# Lister les snapshots
restic snapshots

# Restaurer le dernier snapshot dans /restore
restic restore latest --target /restore

# Remettre les fichiers dans le cluster
rclone sync /restore/staging/documents vault:documents
```

### Test de restauration automatisé

```bash
./backup/restore-test.sh
# ✔ Jeu de données créé (N fichiers, checksums enregistrés)
# ✔ Sauvegarde effectuée
# ✔ Données supprimées
# ✔ Restauration depuis snapshot
# ✔ Checksums identiques  →  RESULT: PASS
```

Ce test doit être exécuté **régulièrement** : *une sauvegarde jamais restaurée n'est pas une sauvegarde.*

---

## 13. 📊 Supervision (Prometheus / Grafana)

Extrait de `monitoring/prometheus.yml` :

```yaml
global:
  scrape_interval: 30s

rule_files:
  - alerts.yml

scrape_configs:
  - job_name: minio-cluster
    metrics_path: /minio/v2/metrics/cluster
    static_configs:
      - targets: ["minio1:9000"]
```

**Alertes de base** (`monitoring/alerts.yml`) :
- `MinIOInstanceDown` : un nœud ne répond plus depuis 2 min
- `MinIOClusterCapacityLow` : capacité utilisable libre inférieure à 20 %
- `MinIOBackupExporterSilent` : exporter ou métrique de sauvegarde absente
- `MinIOBackupFailed` : la dernière sauvegarde a échoué (`minvault_backup_success == 0`)
- `MinIOBackupStale` : dernière sauvegarde réussie > 26 h
- `MinVaultRestoreTestFailed` : dernier test de restauration en échec
- `MinVaultRestoreTestStale` : aucun test de restauration réussi depuis 8 jours
- `AuditJournalNearCap` : taille du journal d'audit > 900 000 000 octets pendant 5 min (`audit-receiver:9102/metrics`)
- `MinIOMirrorFailed` : la dernière réplication miroir a échoué (`minvault_mirror_success == 0` pendant 5 min)
- `MinIOMirrorLagHigh` : dernière réplication miroir réussie > 26 h (`minvault_mirror_last_success_timestamp_seconds`)

> Les noms exacts des métriques dépendent de la version de MinIO (ex. `minio_cluster_capacity_usable_free_bytes`). Vérifiez-les depuis l'endpoint avant d'écrire vos règles.

Prometheus est configuré pour transmettre les alertes à Alertmanager (`prom/alertmanager:v0.28.1`, image épinglée par digest). Le récepteur `local` ne transmet rien hors de la pile; configurez un récepteur e-mail ou webhook avant de compter sur une notification opérationnelle.

---

## 14. 🛡️ Sécurité

- 🔑 **Secrets** hors Git (`.env`, `.gitignore`) ; analyse automatique via Gitleaks et Trivy (`.github/workflows/security.yml`)
- 🔒 **TLS** obligatoire (Nginx, en-têtes de sécurité et TLS moderne) ; certificats Let's Encrypt en production
- 🔐 **Chiffrement au repos (v1.1)** : `SSE-S3` activé par défaut sur tous les buckets du cluster et sur `minio-backup` via la clé maître `MINIO_KMS_SECRET_KEY` (approche *forward-only*, clé non rotative ; voir [`docs/adr/0001-sse-s3-static-key-forward-only.md`](docs/adr/0001-sse-s3-static-key-forward-only.md))
- 🔄 **Rotation des credentials (v1.1)** : `./scripts/rotate-credential.sh <compte>` prend en charge les six comptes de base (`app-docs`, `app-media`, `app-logs`, `auditeur`, `backup-agent`, `app-portal`). MinIO remplace leur secret en place; le consommateur concerné est ensuite redémarré pour relire `.env`. `backup-writer` et `backup-pruner` ne sont pas inclus dans ce script. Les comptes root, `RESTIC_PASSWORD` et `MINIO_KMS_SECRET_KEY` sont hors périmètre (voir [`docs/adr/0003-rotation-in-place-maintenance-window.md`](docs/adr/0003-rotation-in-place-maintenance-window.md)).
- 👤 **Moindre privilège** : un utilisateur = une politique minimale ; le root n'est utilisé que pour l'administration
- 🚫 **Aucun accès anonyme** (`mc anonymous set none`)
- 🧱 **Réseau Docker isolé** : seuls Nginx (et éventuellement Grafana/Prometheus/API) sont exposés ; `audit-receiver` et `minio-backup` ne publient aucun port sur l'hôte
- 🧾 **Journal d'audit interne (v1.1)** : le service `audit-receiver` collecte les webhooks S3 du cluster et de `minio-backup` dans `/var/log/audit/events.ndjson` (volume `audit-journal`, rotation quotidienne gzip, rétention 90 jours, plafond 1 GiB). Consultation via `docker compose exec audit-receiver tail -n 50 /var/log/audit/events.ndjson`. Limites assumées : livraison best-effort, stockage mono-hôte, journal non infalsifiable ([`docs/adr/0002-audit-trail-self-hosted-best-effort.md`](docs/adr/0002-audit-trail-self-hosted-best-effort.md))
- 🧊 **Immuabilité** : Object Lock Compliance et versionnage sur `backups-immutable` (Site A) et les buckets miroir MinIO nouvellement créés avec `--with-lock`. Le dépôt `restic-repo` est versionné mais sans Object Lock.
- 🧪 **Images figées** par digest et analyse de vulnérabilités (Trivy)
- 📏 **Limitation de débit / taille** configurée dans Nginx

### Portée réelle de l’immuabilité

Sur `minio-backup`, le compte `backup-writer` écrit dans `restic-repo` et les buckets miroir. Son IAM autorise `ListBucket`, `GetObject`, `PutObject` et `DeleteObject` uniquement sur les clés de verrou restic (`restic-repo/locks/*` et `restic-repo/*/locks/*`). Restic 0.17.3 a été testé empiriquement : cette suppression ciblée est nécessaire pour ses verrous; `backup`, `check` et les opérations ordinaires réussissent, tandis que le compte writer ne peut pas exécuter `forget --prune`. `backup-prune` utilise séparément `backup-pruner`, seul compte de service non-root autorisé à supprimer des objets du dépôt, avec une politique limitée à `restic-repo`.

Le bucket `restic-repo` est versionné et ses anciennes versions expirent après 30 jours par ILM, mais il n'a pas Object Lock : les verrous restic doivent pouvoir être supprimés et la rétention doit pouvoir purger des objets. Ainsi, l'IAM du writer interdit la purge générale de l'historique, mais ne rend pas le dépôt restic WORM. Les buckets de sauvegarde `backups-immutable` (Site A) et `MIRROR_BUCKET_PREFIX-<bucket>` (minio-backup) sont créés avec Object Lock Compliance et une rétention `BACKUP_RETENTION` (30 jours par défaut); les écritures successives y créent des versions protégées.

MinIO refuse l’activation d’Object Lock sur un bucket préexistant sans verrouillage. Si `make init` signale cette situation, choisissez un préfixe neuf, exécutez `make init`, puis copiez les objets courants depuis les anciens buckets avec `rclone copy` et vérifiez-les avant de retirer l’ancien stockage. Cette copie ne reconstitue pas l’historique des versions. Pour une cible S3 externe, la création/verrouillage des buckets et leur politique de rétention restent à la charge de l’opérateur; le projet ne promet pas d’Object Lock externe sans vérification.

---

## 15. ✅ Tests

| Test | Fichier | Vérifie |
|------|---------|---------|
| Smoke test | `scripts/smoke-test.sh` | Cluster up, API répond, console accessible |
| Droits d'accès | `tests/test_policies.sh` | Refus d'accès inter-bucket |
| Accès anonyme | `tests/test_anonymous.sh` | Refus 403 sans identifiants |
| Versionnage | `tests/test_versioning.sh` | Suppression récupérable |
| Sauvegarde et miroir | `tests/test_mirror.sh` | Copie miroir, sauvegarde et restauration après panne du site |
| Restauration | `backup/restore-test.sh` | Checksums identiques après restauration |
| Tolérance aux pannes | `tests/test_mirror.sh` | Bascule Site B et restauration après arrêt de Site A |
| Chiffrement SSE-S3 | `tests/test_sse.sh` | Chiffrement `AES256` par défaut sur cluster et `minio-backup` |
| Object Lock (WORM) | `tests/test_object_lock.sh` | Refus de suppression d'un objet verrouillé sur `backups-immutable` |
| Audit S3 | `tests/test_audit.sh` | Traçabilité `primary` / `backup` et persistance après redémarrage |
| Rotation credentials | `tests/test_credential_rotation.sh` | Rejet de l'ancien secret, validation du nouveau et cycle des 6 comptes de base |
| Supervision | `.github/workflows/v07-monitoring.yml` | 4 cibles MinIO, exporter backup, Grafana et règles chargées |
| Forteresse v1.1 | `.github/workflows/v11-forteresse.yml` | Chaîne d'audit et rotation des 6 credentials de base |
| Miroir & failover | `tests/test_mirror.sh` | Réplication Site B, conservation après suppression, bascule totale de Site A et restauration SHA-256 |
| Miroir v1.2 | `.github/workflows/v12-miroir.yml` | Profil `site-b`, failover/restauration et métriques/alertes miroir |
| Sécurité CI | `.github/workflows/security.yml` | Détection de secrets (Gitleaks) et vulnérabilités (Trivy) |
| Tests audit/exporter | `tests/test_audit_receiver.py`, `tests/test_backup_exporter.py` | Rotation, plafonds, rétention et métriques PASS/FAIL, RTO/RPO |

Exécution du test de restauration v0.6 :

```bash
docker compose build backup
docker compose run --rm backup /usr/local/bin/restore-test.sh
# attendu : RESULT: PASS

# Vérification complémentaire du dépôt restic
docker compose run --rm backup restic check
```

Le workflow GitHub Actions [`.github/workflows/v06-restore.yml`](.github/workflows/v06-restore.yml) exécute cette validation dans un runner Docker, vérifie les checksums, `restic check` et le statut persistant `result=PASS`.

Validation de la supervision :

```bash
docker compose up -d backup-exporter alertmanager prometheus grafana
curl -fsS http://localhost:9090/-/ready
curl -fsS http://localhost:3000/api/health
```

Le workflow [`.github/workflows/v07-monitoring.yml`](.github/workflows/v07-monitoring.yml) vérifie automatiquement les quatre cibles MinIO, la métrique `minvault_backup_success`, Grafana et les règles `MinIOInstanceDown` / `MinIOBackupStale`.

---

## 16. 📚 Documentation de l'API

MinVault utilise l'**API S3 standard** : la référence est la documentation Amazon S3 / MinIO. Le fichier [`docs/openapi-s3.yaml`](docs/openapi-s3.yaml) documente au format **OpenAPI 3** :

- les opérations S3 utilisées dans le projet (`PUT/GET/DELETE Object`, `ListObjectsV2`, `ListObjectVersions`, `PutBucketVersioning`…) ;
- les endpoints de service (santé : `/minio/health/live`, `/minio/health/cluster`, métriques : `/minio/v2/metrics/cluster`) ;
- les schémas d'authentification (AWS Signature V4) et des exemples de requêtes.

Exemples d'usage :

```bash
# aws-cli
aws --endpoint-url https://s3.localhost:8443 s3 cp fichier.txt s3://documents/

# Python (boto3)
import boto3
s3 = boto3.client("s3", endpoint_url="https://s3.localhost:8443",
                  aws_access_key_id="app-media", aws_secret_access_key="***")
s3.put_object(Bucket="media", Key="hello.txt", Body=b"bonjour")
```

Le portail applicatif **FastAPI** (v1.3, exposé uniquement en HTTPS sur `https://portal.localhost:8443`) dispose de son propre contrat généré [`api/openapi.yaml`](api/openapi.yaml) ainsi que de l'interface web `/ui` (liste, upload streamé, URL pré-signée, historique des versions et restauration non destructive).

---

## 17. ⚠️ Limites connues et pistes d'amélioration

**Limites**
- Un cluster sur **une seule machine** (Docker) protège des pannes de conteneurs/volumes, pas de la perte de l'hôte entier.
- La sauvegarde « hors site » est **simulée** si tout tourne sur la même machine.
- Les certificats auto-signés ne conviennent qu'au développement.
- Le chiffrement SSE-S3 est *forward-only* (les objets antérieurs restent en clair jusqu'à réécriture manuelle) et la clé maître `MINIO_KMS_SECRET_KEY` n'est pas rotative.
- Le journal d'audit interne (`audit-receiver`) repose sur une livraison *best-effort*, un stockage mono-hôte (`audit-journal`) et n'est pas infalsifiable (voir [`docs/adr/0002-audit-trail-self-hosted-best-effort.md`](docs/adr/0002-audit-trail-self-hosted-best-effort.md)).
- Les fonctionnalités MinIO Community évoluent (certaines fonctions de la console ont été restreintes selon les versions) : consulter les notes de version.

**Pistes**
- Réplication de sites (*site replication* / *bucket replication*) entre deux clusters
- Chiffrement SSE-KMS, SSO/OIDC (Keycloak)
- Déploiement Kubernetes (opérateur MinIO) ou Terraform/Ansible
- Alertes via Alertmanager → e-mail / Telegram
- Comparaison de performances (`warp`) et plan de capacité

---

## 18. 📦 Livrables du projet

| Axe | Livrable | Emplacement / statut |
|-----|----------|----------------------|
| **Veille technologique** | Fiche de 2 pages : état de l'art, comparaison ≥ 3 outils, avantages, limites et sources | [`docs/Fiche_Veille_Technologique_MinVault_Groupe_9_Final.pdf`](docs/Fiche_Veille_Technologique_MinVault_Groupe_9_Final.pdf) |
| **Technique** | Dépôt Git, README, démo fonctionnelle, Docker Compose, tests de base, doc d'API (OpenAPI) | [dépôt GitHub public](https://github.com/antraty/MinVault) |
| **Publication** | Article/tutoriel et **vidéo de démo 3–5 min** | Vidéo locale disponible ; article encore en brouillon |
| **Branding** | Nom, logo, charte graphique minimale, bannière du dépôt, présentation d'équipe | [`docs/branding/`](docs/branding/) et section Équipe ci-dessous |
| **Participation communautaire** | Contribution externe (réponse Stack Overflow, issue/PR utile, meetup, atelier) | Réponse préparée localement, non publiée ; contribution externe à réaliser |

**Liens :**
- 🎬 Vidéo de démo (2 min 56 s, voix off française) : [`docs/video/minvault-demo.mp4`](docs/video/minvault-demo.mp4) — portail, buckets, sécurité, console MinIO, Grafana et test de sauvegarde/restauration
- 🎬 Tutoriel (3 min 41 s, voix off française) : [`docs/video/minvault-tutoriel.mp4`](docs/video/minvault-tutoriel.mp4) — présentation globale : objectifs, architecture, parcours d'un fichier et limites
- 📝 Article/tutoriel (brouillon local, à publier) : [`docs/article-minvault.md`](docs/article-minvault.md)
- 🤝 Réponse communautaire préparée, non publiée : [`docs/contribution-communautaire.md`](docs/contribution-communautaire.md).

### Livrable minimal (50 h)
> Cluster MinIO · Buckets sécurisés · Sauvegarde planifiée · Test de restauration

---

## 19. 👥 Équipe, licence et références

| Membre | Rôle | Activités |
|---|---|---|
| ANTRATIA | Chef de projet | Planning, coordination, suivi et échanges |
| RAJAONARINALALA Amboaranajoro Eddie Mickael | Développeur intégral | Intégration au serveur de stockage S3, API et tests |
| RATOVOHARISON Aroniaina Fortunat | Infrastructure / DevOps | Docker Compose, déploiement, sauvegardes et monitoring |
| ANDRIANAVALONA Ango Valintsafidy | Sécurité | IAM, chiffrement et gestion des secrets |
| RAJAONAH Tendrilalaina Herimino | Responsable communication / documentation | README, fiche de veille, article de blog et vidéo de démonstration |

**Licence du projet :** MIT (voir [`LICENSE`](LICENSE)). Les licences des dépendances sont distinctes : vérifier leurs conditions avant redistribution.

**Références**
- MinIO — <https://min.io/docs/>
- restic — <https://restic.readthedocs.io/>
- rclone — <https://rclone.org/docs/>
- Nginx — <https://nginx.org/en/docs/>
- Prometheus — <https://prometheus.io/docs/>
- Documentation Amazon S3 (API de référence) — <https://docs.aws.amazon.com/s3/>

---

<p align="center"><i>MinVault — Vos données, votre infrastructure, votre contrôle.</i></p>
