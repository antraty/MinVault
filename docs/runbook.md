# Runbook MinVault — v1.0 Stable

Ce runbook décrit le cluster MinVault, sa configuration, sa supervision et ses procédures d'exploitation.

## Prérequis

- Docker 24 ou supérieur
- Docker Compose v2 (`docker compose version`)
- `curl`, `openssl`
- Le client MinIO `mc`

## Préparer les certificats et les hôtes locaux

Depuis la racine du dépôt :

```bash
cp .env.example .env
# Remplacer toutes les valeurs CHANGER_ dans .env par des secrets forts
```

Les noms `s3.localhost` et `console.localhost` sont généralement résolus vers `127.0.0.1` par les navigateurs modernes. Si ce n’est pas le cas, ajouter ces lignes au fichier `/etc/hosts` :

```text
127.0.0.1 s3.localhost console.localhost
```

## Démarrage

```bash
make up
docker compose ps
```

Le service `nginx` attend que les quatre nœuds MinIO soient sains. Le gateway utilise les ports configurés dans `.env` (8080/8443 par défaut) :

```bash
curl --insecure --fail https://s3.localhost:8443/healthz
curl --insecure --fail --head http://s3.localhost:8080/healthz
```

La première commande doit renvoyer `ok`. La seconde doit afficher une redirection `301` vers HTTPS.

## Accès aux services

| Service | URL |
|---|---|
| API S3 | `https://s3.localhost:8443` |
| Console MinIO | `https://console.localhost:8443` |
| Grafana (Supervision) | `https://grafana.localhost:8443` |

Ouvrir la console dans un navigateur et accepter l’exception du certificat auto-signé de développement. Les ports `9000` à `9003` et `9001` des nœuds MinIO ne sont plus publiés sur l’hôte : les clients passent par Nginx.

## Configurer `mc` via le gateway

`mc` doit accepter le certificat de développement auto-signé :

```bash
mc alias set --insecure vault https://s3.localhost:8443 \
  "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"

mc admin info --insecure vault
```

## Initialiser les buckets et les comptes dédiés

Après avoir renseigné les secrets applicatifs dans `.env`, charger les variables puis lancer le provisioning :

```bash
set -a; . ./.env; set +a
./minio/init.sh
```

Le script est idempotent : il peut être relancé après une erreur ou un redémarrage. Il crée les buckets `documents`, `media`, `logs` et `backups`, désactive l’accès anonyme, active le versionnage, installe les règles ILM et configure les utilisateurs.

Le bucket historique `backups` ne peut pas recevoir Object Lock après sa création. Le provisioning crée donc `backups-immutable` avec Object Lock en mode Compliance et une rétention par défaut (`BACKUP_RETENTION`, 30 jours par défaut). Le compte `backup-agent` peut lire et écrire dans ce bucket, mais ne possède pas le droit IAM de suppression. Les objets ne peuvent être supprimés qu'après la période de rétention.

Vérifier le verrouillage :

```bash
bash tests/test_object_lock.sh
mc --insecure retention info vault/backups-immutable
```

### Sauvegarde quotidienne et rétention isolée

Sur `minio-backup`, `backup-writer` est utilisé par le service `backup` pour les écritures restic et miroir. Sa politique autorise `ListBucket`, `GetObject`, `PutObject`, plus `DeleteObject` uniquement sur les clés de verrou restic (`restic-repo/locks/*`). Restic 0.17.3 a été vérifié en situation : sans cette suppression restreinte, il laisse ses verrous; avec elle, `backup`, `check` et les gros packs fonctionnent, tandis que `forget --prune` échoue faute de droit de suppression sur les données.

Le service `backup-prune` possède l’identité distincte `backup-pruner` et exécute `forget --prune` selon `PRUNE_CRON` (dimanche 04:00 par défaut). Le bucket `restic-repo` est versionné sans Object Lock : les verrous doivent être supprimables et la rétention doit supprimer des objets. L’ILM expire les versions non courantes après 30 jours. Les miroirs `MIRROR_BUCKET_PREFIX-<bucket>` ont Object Lock Compliance et la rétention `BACKUP_RETENTION`; l’identité quotidienne ne peut pas les supprimer. Les secrets root de `minio-backup` ne sont pas transmis aux services `backup` ni `backup-prune`.

MinIO refuse `mc retention set --default ...` sur un bucket préexistant sans Object Lock; `mc mb --with-lock` ne le convertit pas. Si le provisioning échoue sur un ancien bucket non verrouillé, configurez un préfixe neuf (ex. `minvault-locked`), relancez `make init`, copiez les objets courants avec `rclone copy remote:<ancien-bucket> remote:<nouveau-bucket>`, puis vérifiez les données avant de retirer l’ancien bucket. Cette copie ne migre pas l’historique des versions. Pour une cible S3 externe, l’opérateur doit créer et tester des buckets compatibles Object Lock; le projet ne configure pas leur verrouillage.

## Chiffrement au repos (v1.1)

Tous les nouveaux objets écrits dans le cluster et dans `minio-backup` sont chiffrés en SSE-S3 avec la clé maître définie par `MINIO_KMS_SECRET_KEY`. Le chiffrement est appliqué par défaut au niveau de chaque bucket : un client qui n’envoie pas d’en-tête de chiffrement obtient malgré tout un objet chiffré.

Générer la clé avant le premier démarrage :

```bash
printf 'minvault-sse:%s\n' "$(openssl rand -base64 32)" >> .env
```

La clé doit avoir la forme `nom:secret-base64` et décoder exactement 32 octets. `minio/init.sh` refuse de s’exécuter sinon, et MinIO refuse de démarrer si la valeur est mal formée.

**Secret de dernier recours.** Perdre cette clé rend les objets chiffrés définitivement indéchiffrables. Elle se sauvegarde hors du dépôt, au même rang que `RESTIC_PASSWORD`. Elle **n’est pas rotative** : la changer rendrait tous les objets existants illisibles (voir `docs/adr/0001`).

**Chiffrement forward-only.** Les objets écrits avant l’activation restent en clair. Pour les réécrire, en fenêtre de maintenance, recopier chaque objet sur lui-même en remplaçant ses métadonnées (CopyObject avec `REPLACE`). Une recette sûre passe par une clé temporaire :

```bash
# Exemple pour un objet précis ; généraliser avec une boucle sur la liste des objets.
mc --insecure cp vault/documents/objet.txt vault/documents/.rewrite/objet.txt
mc --insecure cp vault/documents/.rewrite/objet.txt vault/documents/objet.txt
mc --insecure rm vault/documents/.rewrite/objet.txt
```

Sur un bucket versionné, les anciennes versions en clair subsistent comme versions non courantes jusqu’à leur expiration ILM : la réécriture ne les efface pas. Sur `backups-immutable`, la rétention Compliance interdit la suppression : la réécriture n’y est possible que pour de nouveaux objets.

Vérifier le chiffrement effectif :

```bash
mc --insecure stat --json vault/documents/objet.txt | grep -i server-side-encryption
bash tests/test_sse.sh
```

## Journal d'audit interne (v1.1)

Les quatre nœuds du cluster (`source=primary`) ainsi que `minio-backup` (`source=backup`) émettent leurs événements d'audit S3 par webhook HTTP vers le service interne `audit-receiver` (`http://audit-receiver:9102/audit?source=...`). Les lectures sont auditées au même titre que les écritures. `audit-receiver` n'expose aucun port sur l'hôte (isolation réseau Compose) et démarre avant les instances MinIO (`service_healthy`).

### Emplacement, consultation et cycle de vie

- **Fichier actif :** `/var/log/audit/events.ndjson` dans le conteneur `audit-receiver` (persisté sur le volume Docker nommé `audit-journal`, format NDJSON avec champ `source`).
- **Rotation :** quotidienne (en UTC) ou dès atteinte du plafond, avec compression `gzip` (`events-YYYYMMDDTHHMMSS-*.ndjson.gz`).
- **Rétention :** 90 jours (`RETENTION_SECONDS`).
- **Plafond de taille :** 1 GiB (`1024^3` octets) sur l'ensemble du journal actif et des archives ; les archives les plus anciennes sont purgées en premier si le plafond est atteint.

Consulter le journal en tant qu'opérateur :

```bash
docker compose exec audit-receiver cat /var/log/audit/events.ndjson
docker compose exec audit-receiver tail -n 50 /var/log/audit/events.ndjson
docker compose exec audit-receiver ls -lh /var/log/audit
```

### Métriques, santé et alerte Prometheus

`audit-receiver` expose `/health` et `/metrics` sur le port interne `9102`. Prometheus collecte ces métriques (`job_name: audit`) :

- `audit_events_total{source="primary|backup|unknown"}` : nombre d'événements reçus ;
- `audit_webhook_errors_total{source="primary|backup|unknown"}` : nombre d'erreurs ou de requêtes rejetées ;
- `audit_journal_bytes` : taille totale du journal actif et des archives compressées.

L'alerte Prometheus **`AuditJournalNearCap`** (`monitoring/alerts.yml`, sévérité `warning`) se déclenche lorsque `audit_journal_bytes` dépasse `900000000` octets pendant plus de 5 minutes.

Valider la chaîne d'audit :

```bash
set -a; . ./.env; set +a
bash tests/test_audit.sh
```

### Limites architecturales assumées

Conformément à [`docs/adr/0002-audit-trail-self-hosted-best-effort.md`](adr/0002-audit-trail-self-hosted-best-effort.md), ce journal repose sur trois limites explicites :

1. **Livraison best-effort :** la persistance n'est pas garantie en cas d'indisponibilité prolongée d'`audit-receiver` ou d'erreur d'écriture (les rejets et échecs restent visibles via `audit_webhook_errors_total`).
2. **Stockage mono-hôte :** les journaux résident sur le volume Docker local `audit-journal` ; la perte de l'hôte entraîne la perte du journal.
3. **Non infalsifiable :** il n'existe ni signature cryptographique ni stockage WORM ; un opérateur disposant d'un accès root sur l'hôte peut modifier ou supprimer les fichiers du volume.

## Rotation des credentials de service (v1.1)

La rotation remplace en place le secret d'un credential de service avec une courte fenêtre de maintenance, sans modifier le nom de l'utilisateur ni les politiques associées (voir [`docs/adr/0003-rotation-in-place-maintenance-window.md`](adr/0003-rotation-in-place-maintenance-window.md)). La cadence recommandée est de **90 jours**, déclenchée manuellement par l'opérateur (jamais planifiée automatiquement).

### Comptes pris en charge

| Compte | Variable `.env` | Consommateur Compose |
|---|---|---|
| `app-docs` | `APP_DOCS_SECRET` | Aucun dans la pile avant v1.3 |
| `app-media` | `APP_MEDIA_SECRET` | Aucun dans la pile avant v1.3 |
| `app-logs` | `APP_LOGS_SECRET` | Aucun dans la pile avant v1.3 |
| `auditeur` | `AUDITOR_SECRET` | Aucun dans la pile avant v1.3 |
| `backup-agent` | `BACKUP_AGENT_SECRET` | Service `backup` (recréé automatiquement) |
| `app-portal` | `APP_PORTAL_SECRET` | Service `api` (recréé automatiquement) |

### Procédure opérateur

```bash
./scripts/rotate-credential.sh <compte>
```

Déroulement automatisé du script :

1. Prise d'un verrou exclusif (`/tmp/minvault-rotate.lock` via `flock`) pour interdire deux rotations concurrentes.
2. Génération d'un secret alphanumérique aléatoire de 32 caractères (`openssl rand`).
3. Pour `backup-agent`, arrêt préalable du conteneur `backup` (`docker compose stop backup`).
4. Suppression puis recréation du compte dans MinIO (`mc admin user remove` puis `mc admin user add`) et réapplication des politiques et du groupe éventuel (`auditors`).
5. **Mise à jour atomique de `.env`** : écriture dans `.env.tmp` puis remplacement par renommage atomique (`mv`), uniquement si toutes les commandes `mc admin` ont réussi. En cas d'échec côté MinIO, `.env` conserve son contenu initial ; aucun ancien secret n'est conservé et la reprise après incident consiste à relancer la commande.
6. Pour `backup-agent`, recréation automatique du conteneur `backup` (`docker compose --env-file ./.env up -d --no-deps --force-recreate backup`) afin qu'il charge le nouveau secret.

> Pour `app-docs`, `app-media`, `app-logs` et `auditeur`, aucun consommateur interne n'est encore déployé dans la pile Compose avant v1.3 : si des clients ou applications externes utilisent ces identifiants, ils doivent être redémarrés ou rechargés manuellement après la rotation.

### Secrets explicitement hors périmètre

Le script refuse tout compte non listé ci-dessus. Restent strictement hors rotation automatisée :

- **Comptes root** (`MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD`, `BACKUP_MINIO_ROOT_USER` / `BACKUP_MINIO_ROOT_PASSWORD`) : hors périmètre tant que le service `api` s'authentifie avec les identifiants root.
- **`RESTIC_PASSWORD`** : secret de dernier recours du dépôt chiffré ; toute modification relève d'une cérémonie manuelle dédiée.
- **`MINIO_KMS_SECRET_KEY`** : clé maître SSE immuable par conception (`docs/adr/0001-sse-s3-static-key-forward-only.md`) ; la changer rendrait tous les objets chiffrés existants indéchiffrables.

Valider la rotation de bout en bout sur les 5 comptes (attention : cette commande modifie `.env` et invalide les secrets courants) :

```bash
ALLOW_CREDENTIAL_ROTATION=1 bash tests/test_credential_rotation.sh
```

## Opérations S3 de base

```bash
mc mb --ignore-existing --insecure vault/documents
printf 'MinVault v1.0\n' > /tmp/minvault-demo.txt
mc cp --insecure /tmp/minvault-demo.txt vault/documents/
mc ls --insecure vault/documents
mc cp --insecure vault/documents/minvault-demo.txt /tmp/minvault-restored.txt
cmp /tmp/minvault-demo.txt /tmp/minvault-restored.txt

# URL pré-signée accessible via le gateway
mc share download --insecure vault/documents/minvault-demo.txt
```

## Validation des droits, du versionnage et de l'anonymat

Les scripts de test automatisés valident ces mécanismes à chaque modification :

```bash
./tests/run-tests.sh
```

## Supervision et Alertes (v0.7)

MinVault intègre une supervision complète via Prometheus et Grafana.

- **URL Grafana :** `https://grafana.localhost:8443`
- **Dashboard :** "MinVault Overview" (provisionné automatiquement)
- **Alertes :** Configurées dans `monitoring/alerts.yml`, remontent dans le dashboard Grafana et via le service Alertmanager si configuré.

## Sauvegarde planifiée (v0.5)

La cible `minio-backup` est une instance MinIO séparée du cluster principal. Le service `backup` synchronise les buckets applicatifs avec `rclone`, crée un dépôt restic chiffré et applique la rétention `7 jours / 4 semaines / 6 mois`.

Pour lancer une sauvegarde immédiatement :

```bash
docker compose run --rm backup /usr/local/bin/backup.sh
```

Consulter le statut et les logs :

```bash
docker compose exec backup cat /status/last_backup.status
docker compose exec backup cat /status/last_backup.prom
docker compose exec backup tail -n 100 /var/log/minvault/backup.log
```

## Restauration automatisée (v0.6)

Le scénario de test de restauration complet est automatisé :

```bash
docker compose run --rm backup /usr/local/bin/restore-test.sh
```

Si le test affiche `RESULT: PASS`, les sauvegardes sont intègres et restaurables.


Le fichier `last_backup.prom` expose notamment `minvault_backup_success`, `minvault_backup_timestamp_seconds` et `minvault_backup_duration_seconds`. Un code de retour non nul indique un échec exploitable par cron ou une supervision ultérieure.

Vérifier manuellement le dépôt restic :

```bash
docker compose run --rm backup restic snapshots
docker compose run --rm backup restic check
```

La première exécution initialise le dépôt. Les exécutions suivantes sont incrémentales grâce à la déduplication restic.

## Miroir de réplication et stratégie 3-2-1 (v1.2)

Le script autonome `/usr/local/bin/mirror.sh` (exécuté automatiquement à la fin de `backup.sh` et appelable à la demande) lit les buckets `MIRROR_BUCKETS` (`documents media logs` par défaut) sur Site A via le credential de service `backup-agent` (alias `vault`) et les copie de façon non destructive (`rclone copy --fast-list --checksum`) vers `${MIRROR_BUCKET_PREFIX}-<bucket>` sur la cible configurée (alias `remote`). Les buckets sont provisionnés avant le miroir; l’identité quotidienne ne peut pas les créer ni les supprimer. Les suppressions sur Site A ne sont jamais propagées vers le miroir.

Pour désactiver le miroir sans toucher au dépôt `restic`, définir `MIRROR_ENDPOINT=` (valeur vide) dans `.env` : `mirror.sh` sort alors immédiatement avec le code `0` sans écrire de statut miroir.

### Matrice de la stratégie 3-2-1

| Copie | Emplacement | Mécanisme | Chiffrement / Protection |
|---|---|---|---|
| **Copie 1 (primaire)** | Cluster Site A (`minio1..4`, erasure coding) | Écriture applicative HTTPS/TLS via Nginx | SSE-S3 (`Clé maître SSE`) + versionnage + Object Lock Compliance sur `backups-immutable` |
| **Copie 2 (sauvegarde locale indépendante)** | Instance `minio-backup` (`restic-repo`) | `rclone sync` + `restic` incrémental quotidien; rétention par `backup-prune` | Chiffrement client `restic` (`RESTIC_PASSWORD`) + SSE-S3 + versionnage; sans Object Lock car restic supprime ses verrous et le pruner doit purger |
| **Copie 3 (hors site / Site B)** | Cible S3 externe (MinIO Site B, Backblaze B2, Wasabi) | `mirror.sh` (`rclone copy` non destructif) | TLS en transit ; chiffrement à destination selon politique du fournisseur |

> Si `MIRROR_ENDPOINT` reste sur `http://minio-backup:9000` (valeur par défaut locale), la copie 3 partage le même hôte que la copie 2 : configurer un site distant indépendant avant de déclarer la règle 3-2-1 satisfaite en production.

### Paramétrage des cibles S3 externes

| Cible | `MIRROR_PROVIDER` | `MIRROR_REGION` (exemple) | `MIRROR_ENDPOINT` (exemple) |
|---|---|---|---|
| **MinIO Site B** | `Minio` | `us-east-1` | `https://s3-site-b.exemple.net` |
| **Backblaze B2 (S3)** | `Other` | `eu-central-003` | `https://s3.eu-central-003.backblazeb2.com` |
| **Wasabi** | `Wasabi` | `eu-central-1` | `https://s3.eu-central-1.wasabisys.com` |

**Rappel chiffrement (SSE-S3, TLS et `restic`) :** les objets protégés en SSE-S3 sur Site A sont déchiffrés à la lecture par MinIO (`backup-agent`), transitent chiffrés par **TLS** vers la cible `MIRROR_ENDPOINT`, puis sont stockés selon la politique de chiffrement configurée sur le bucket distant (activer le chiffrement par défaut côté fournisseur pour B2, Wasabi ou Site B ; la `Clé maître SSE` de Site A n'est pas exportée). À l'inverse, le dépôt `restic` reste chiffré de bout en bout côté client par `RESTIC_PASSWORD`.

### Exploitation, contrôle d'intégrité et alertes

Exécuter un cycle miroir à la demande ou vérifier la parité avec Site A :

```bash
docker compose exec -T backup /usr/local/bin/mirror.sh
for bucket in documents media logs; do
  docker compose exec -T backup rclone check \
    "vault:$bucket" "remote:${MIRROR_BUCKET_PREFIX:-minvault}-$bucket" --one-way
done
```

Pour planifier le miroir à une cadence distincte de `BACKUP_CRON`, renseigner `MIRROR_CRON` dans `.env` (vide par défaut afin d'éviter tout chevauchement).

Supervision exposée par `backup-exporter` (`/status/last_mirror.prom`, omis si le miroir n'a jamais tourné) :

- `minvault_mirror_success` (`1` si tous les buckets ont réussi, `0` si au moins un bucket échoue) ;
- `minvault_mirror_last_success_timestamp_seconds` (horodatage du dernier run complet sans erreur, conservé en cas d'échec partiel) ;
- `minvault_mirror_duration_seconds` (durée de la dernière exécution).

Alertes associées dans `monitoring/alerts.yml` :
- **`MinIOMirrorFailed`** (`critical`, `5m`) : `minvault_mirror_success == 0` ;
- **`MinIOMirrorLagHigh`** (`warning`, `10m`) : aucune réplication complète réussie depuis plus de 26 heures (`> 93600` s).

### Procédure de bascule (failover) et restauration depuis Site B

En cas de sinistre sur Site A (ou pour valider le scénario avec le profil Compose `--profile site-b` et `bash tests/test_mirror.sh`) :

1. **Vérifier les données disponibles sur Site B** (directement depuis le réseau Compose ou via l'endpoint S3 distant) :

```bash
docker compose exec -T backup rclone lsf "remote:${MIRROR_BUCKET_PREFIX:-minvault}-documents"
```

2. **Rétablir ou reconstruire Site A** puis attendre que les quatre nœuds MinIO et la passerelle Nginx soient à nouveau sains et en quorum :

```bash
docker compose start minio1 minio2 minio3 minio4
curl --insecure --fail https://s3.localhost:8443/minio/health/live
mc --insecure admin info vault
./minio/init.sh
```

3. **Restaurer les buckets depuis Site B vers Site A** avec un compte disposant du **droit d'écriture** (l'écriture sur Site A réapplique le chiffrement SSE-S3 par défaut et le versionnage). Le compte `backup-agent` est volontairement en **lecture seule** sur `documents`, `media` et `logs` (voir `minio/policies/backup-readonly.json`) : il ne peut pas servir à la restauration.

```bash
# Alias d'écriture sur Site A (compte opérateur/root, déjà configuré plus haut)
# et alias vers la cible miroir avec ses identifiants dédiés.
set -a; . ./.env; set +a
mc --insecure alias set siteb "$MIRROR_ENDPOINT" \
  "$MIRROR_ACCESS_KEY" "$MIRROR_SECRET_KEY"
for bucket in documents media logs; do
  mc --insecure cp --recursive \
    "siteb/${MIRROR_BUCKET_PREFIX:-minvault}-$bucket/" "vault:$bucket/"
done
```

> Pour le profil Compose local `--profile site-b`, `MIRROR_ENDPOINT` (`http://minio-site-b:9000`) n'est joignable que depuis le réseau Compose : exécuter ces commandes `mc` depuis un conteneur attaché à `minvault_network`, ou dérouler `bash tests/test_mirror.sh`, qui automatise le basculement puis la restauration avec un compte d'écriture.

4. **Contrôler l'intégrité après restauration** (lectures uniquement, sûres en production) :

```bash
for bucket in documents media logs; do
  docker compose exec -T backup rclone check \
    "vault:$bucket" "remote:${MIRROR_BUCKET_PREFIX:-minvault}-$bucket" --one-way
done
```

> Ne pas lancer `tests/test_mirror.sh` sur une instance de production : ce scénario E2E arrête volontairement les quatre nœuds de Site A pour simuler un sinistre. Il est réservé à la validation locale ou CI avec le profil `site-b`.

## Supervision v0.7

Prometheus collecte les métriques du cluster sur `/minio/v2/metrics/cluster` et le service `backup-exporter` relaie le fichier `/status/last_backup.prom` vers `/metrics`.

```bash
docker compose up -d backup-exporter prometheus grafana
curl -fsS http://localhost:9090/-/ready
curl -fsS http://localhost:3000/api/health
curl -fsS http://localhost:9090/api/v1/targets | jq '.data.activeTargets[] | {job, health, instance}'
curl -fsS 'http://localhost:9090/api/v1/rules?type=alert' | jq '.data.groups[].rules[] | {name, state}'
```

Le dashboard **MinVault Overview** est provisionné automatiquement dans Grafana. Les règles principales sont : `MinIOInstanceDown`, `MinIOClusterCapacityLow`, `MinIOBackupFailed` et `MinIOBackupStale`. Une sauvegarde absente depuis plus de 26 heures déclenche `MinIOBackupStale`.

Pour vérifier la fraîcheur de la métrique de sauvegarde :

```bash
docker compose run --rm backup /usr/local/bin/backup.sh
docker compose exec prometheus wget -qO- http://backup-exporter:9101/metrics
```

## Restauration et preuve v0.6

Restaurer manuellement le dernier snapshot dans `/restore` :

```bash
docker compose run --rm backup /usr/local/bin/restore.sh latest /restore
```

Restaurer un snapshot précis :

```bash
docker compose run --rm backup /usr/local/bin/restore.sh SNAPSHOT_ID /restore
```

Le test automatisé crée trois fichiers témoins sous un préfixe unique dans `documents`, enregistre leurs checksums, lance une sauvegarde, supprime les témoins sur la source, restaure uniquement ce préfixe avec `restic restore --include`, puis compare les checksums. Son nettoyage retire aussi les témoins de Site A après un échec; le miroir les exclut pour éviter une course avec les exécutions périodiques. Les anciens témoins WORM éventuellement écrits avant cette exclusion restent protégés jusqu’à l’expiration de leur rétention.

```bash
docker compose build backup
docker compose run --rm backup /usr/local/bin/restore-test.sh
```

Résultat attendu :

```text
RTO_SECONDS: N
RPO_SECONDS: N
RESULT: PASS
```

Le RTO chronomètre uniquement la commande de restauration; il exclut la création des témoins, le backup complet et la comparaison. Le RPO est la constante configurée `BACKUP_RPO_SECONDS` (86 400 secondes par défaut), indépendante de `BACKUP_CRON` : ajustez-la manuellement si la cadence de sauvegarde change. Le résultat persistant comprend aussi `last_success_timestamp_seconds`, préservé lors d’un échec. Par défaut, le conteneur planifie ce test le dimanche à 03:00 (`RESTORE_TEST_CRON`), avant la rétention du dimanche à 04:00. L’exporter expose RTO/RPO et le dernier succès; Prometheus alerte sur un échec et sur plus de huit jours sans test réussi.

La validation automatisée est aussi rejouée par GitHub Actions via [`.github/workflows/v06-restore.yml`](../.github/workflows/v06-restore.yml), déclenché sur push ou manuellement.

## Arrêt et persistance

```bash
# Arrêter les conteneurs sans supprimer les volumes
docker compose down

# Redémarrer : les quatre volumes persistent
docker compose up -d

# Supprimer les volumes et les données locales (irréversible)
docker compose down -v
```

## Dépannage

```bash
docker compose logs --tail=100 nginx minio1 minio2 minio3 minio4
docker compose ps
docker compose config
nginx -t  # uniquement si nginx est installé sur l’hôte
```

Pour régénérer les certificats :

```bash
FORCE_CERT_RENEWAL=1 ./scripts/gen-certs.sh
docker compose restart nginx
```

## Critère de validation v0.6

La version est validée lorsque :

1. `https://s3.localhost:8443` répond via Nginx ;
2. `https://console.localhost:8443` affiche la console MinIO ;
3. HTTP redirige vers HTTPS ;
4. les quatre nœuds MinIO ne publient aucun port directement sur l’hôte ;
5. un fichier peut être envoyé et récupéré via `mc` ou `aws-cli` en HTTPS ;
6. après l’arrêt d’un nœud, le gateway continue de servir le cluster ;
7. `app-media` est refusé sur `documents` ;
8. un objet supprimé reste récupérable avec son ancienne version ;
9. une requête sans identifiants reçoit HTTP 403 ;
10. le dépôt restic est chiffré et contient un snapshot `minvault` ;
11. `restic check` termine avec succès ;
12. `last_backup.status` indique `success=1` après un run ;
13. une seconde exécution réutilise les données déjà présentes grâce à rclone/restic ;
14. `restore.sh` restaure un snapshot vers une cible locale ;
15. `restore-test.sh` affiche `RESULT: PASS` avec des checksums identiques ;
16. le test produit des mesures RTO et RPO.

### Migration des verrous backup et miroir

Avant le premier démarrage de la nouvelle version, arrêter les tâches de sauvegarde
et de miroir, puis supprimer leurs anciens répertoires de verrou vides :

```sh
docker compose run --rm backup rmdir /run/minvault/backup.lock /run/minvault/mirror.lock
```

Cette migration est manuelle et ne doit jamais être exécutée pendant une tâche.
Les nouveaux verrous utilisent `flock` : le noyau libère le verrou à la fermeture
du descripteur, y compris si le conteneur est tué. Le fichier reste présent ;
sa présence ne signifie pas qu'une tâche est active. Aucun verrou périmé
n'est à supprimer manuellement.

### Token du webhook audit

Avant tout déploiement, remplacer le placeholder de
`MINIO_AUDIT_WEBHOOK_AUTH_TOKEN` dans `.env` par un secret aléatoire non vide.
MinIO et le récepteur doivent recevoir exactement la même valeur.
Une valeur vide ou différente entraîne des réponses HTTP 401 du récepteur :
les événements ne sont pas journalisés, même si les sondes de santé restent vertes.

### Permissions du test de versionnage

`test_versioning.sh` écrit les deux versions avec `app-docs`, puis utilise
l'alias administrateur `vault` pour inspecter et purger uniquement sa clé témoin.
`rw-documents` reste volontairement privé de `ListBucketVersions` et de
`DeleteObjectVersion` : une application compromise ne doit pas pouvoir effacer
l'historique. Le compte administrateur est réservé ici au banc d'intégration.
