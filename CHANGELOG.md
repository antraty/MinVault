# Changelog

Toutes les modifications notables de MinVault sont documentées dans ce fichier.

Le format suit les principes de [Keep a Changelog](https://keepachangelog.com/fr-FR/1.1.0/), et les versions suivent le [versionnage sémantique](https://semver.org/lang/fr/).

## [1.3.0] - 2026-12-07 — « Portail »

### Ajouté
- **Identité dédiée `app-portal` & rotation à 6 comptes** : politique `minio/policies/rw-portal.json` limitée à `documents` et `media` sans droit `Delete*`, ajout dans `minio/service-accounts.sh`, arrêt/recréation du conteneur `api` dans `scripts/rotate-credential.sh`, test `tests/test_credential_rotation.sh` sur 6 comptes et amendement `docs/adr/0003-rotation-in-place-maintenance-window.md`.
- **Portail applicatif FastAPI durci (`api/portal/`)** : authentification HTTP Basic en temps constant (`secrets.compare_digest`), liste paginée (`GET /api/v1/files/{bucket}`), URL pré-signées SigV4 (`GET /api/v1/files/{bucket}/{key}/download-url`), upload streamé par blocs de 1 Mio avec plafond `413` (`POST /api/v1/files/{bucket}`), historique des versions et restauration non destructive par `copy_object` (`GET .../versions`, `POST .../restore`).
- **Interface web Jinja2 (`/ui`)** : pages rendues côté serveur (`autoescape=True`, sans JS), garde CSRF (`Origin` / `Sec-Fetch-Site`) sur tous les `POST /ui/*`.
- **Exposition TLS, observabilité & contrats** : vhost Nginx `portal.localhost`, conteneur non-root `read_only`, job Prometheus `portal` + alertes `MinIOPortalDown` / `MinIOPortalErrorRateHigh`, export déterministe `api/openapi.yaml`, déplacement du contrat S3 vers `docs/openapi-s3.yaml`, tests unitaires Stubber (`api/tests/`), E2E (`tests/test_portal.sh`) et workflow `.github/workflows/v13-portail.yml`.

## [1.2.0] - 2026-12-07 — « Miroir »

### Ajouté
- **Script miroir autonome (`backup/mirror.sh`)** : extraction de la copie `rclone copy` hors de `backup.sh` avec verrou dédié (`/run/minvault/mirror.lock`), support no-op (`exit 0`) si `MIRROR_ENDPOINT` est vide, planification cron optionnelle (`MIRROR_CRON`), et appel en fin de `backup.sh` après finalisation de `last_backup.prom`.
- **Support multi-cibles S3 et échecs partiels** : paramétrage `MIRROR_PROVIDER`, `MIRROR_REGION` et `MIRROR_BUCKETS`, itération sur tous les buckets même en cas d'erreur, écriture atomique de `/status/last_mirror.prom` avec préservation de `minvault_mirror_last_success_timestamp_seconds` lors d'un échec.
- **Supervision et alertes de retard de réplication** : extension de `monitoring/backup-exporter/exporter.py` pour exposer `/status/last_mirror.prom` uniquement lorsqu'il existe (aucune métrique `minvault_mirror_*` tant que le fichier est absent), et ajout des alertes `MinIOMirrorFailed` et `MinIOMirrorLagHigh` dans `monitoring/alerts.yml`.
- **Simulation Site B, failover et CI dédiée** : ajout du service optionnel `minio-site-b` (`profiles: ["site-b"]`) dans `docker-compose.yml`, réécriture du test E2E `tests/test_mirror.sh` (témoins SSE-S3, `rclone check --one-way`, conservation après suppression source, arrêt total Site A, attente de santé Site A + Nginx puis restauration vérifiée par `sha256sum`), et workflow `.github/workflows/v12-miroir.yml`.
- **Documentation stratégie 3-2-1** : exemples commentés Site B MinIO, Backblaze B2 (API S3 compatible) et Wasabi dans `.env.example`, matrice 3-2-1, rappels SSE-S3/TLS/`restic` et procédure complète de bascule et restauration dans `docs/runbook.md`.

## [1.1.0] - 2026-12-07 — « Forteresse »

### Ajouté
- **Chiffrement au repos SSE-S3 par défaut** : clé maître statique `MINIO_KMS_SECRET_KEY` partagée entre les quatre nœuds du cluster et `minio-backup`, validation au démarrage Compose et dans `minio/init.sh`, activation par défaut sur tous les buckets (cluster, `restic-repo` et buckets miroir), approche *forward-only* et test dédié (`tests/test_sse.sh`, `docs/adr/0001-sse-s3-static-key-forward-only.md`).
- **Récepteur d'audit interne (`audit-receiver`)** : service interne dédié (`audit/receiver.py`, `audit/Dockerfile`) collectant les webhooks S3 du cluster (`source=primary`) et de `minio-backup` (`source=backup`) dans `/var/log/audit/events.ndjson` sur le volume `audit-journal`, avec rotation quotidienne compressée (gzip), rétention 90 jours et plafond 1 GiB (`docs/adr/0002-audit-trail-self-hosted-best-effort.md`).
- **Supervision du journal d'audit** : exposition de `/health` et `/metrics` (`audit_events_total`, `audit_webhook_errors_total`, `audit_journal_bytes`), collecte Prometheus (`job_name: audit`) et règle d'alerte `AuditJournalNearCap` dans `monitoring/alerts.yml`.
- **Rotation des credentials de service** : script opérateur `scripts/rotate-credential.sh` et module partagé `minio/service-accounts.sh` prenant en charge `app-docs`, `app-media`, `app-logs`, `auditeur` et `backup-agent` avec verrou exclusif, mise à jour atomique de `.env`, recréation automatique du conteneur `backup` pour `backup-agent`, et exclusion explicite des comptes root, `RESTIC_PASSWORD` et `MINIO_KMS_SECRET_KEY` (`docs/adr/0003-rotation-in-place-maintenance-window.md`).
- **Tests bout en bout et CI dédiée** : tests `tests/test_audit.sh` et `tests/test_credential_rotation.sh`, et workflow GitHub Actions `.github/workflows/v11-forteresse.yml` validant l'audit et la rotation des cinq comptes de service.
- **Documentation** : procédures d'exploitation du journal d'audit (dont les trois limites architecturales) et de rotation des credentials dans `docs/runbook.md`, mise à jour de `README.md`, `ROADMAP.md`, `GLOSSARY.md` et ajout des ADR `0001` à `0003`.

## [Non publié]

### Ajouté
- Rétention Object Lock Compliance configurable et test de refus de suppression.
- Contrôle rclone automatisé de l'intégrité de la copie miroir après chaque sauvegarde de test.

## [1.0.0] - 2026-11-19

### Ajouté
- Version stable v1.0 avec documentation globale à jour, runbook complet et validation de l'ensemble de la suite de tests.

## [0.8.0] - 2026-11-19

### Ajouté

- Socle MinIO mono-nœud via Docker Compose.
- Volume Docker nommé pour conserver les objets entre les redémarrages.
- Exemple de configuration sans secrets avec `.env.example`.
- Runbook de démarrage et d'opérations S3 de base.
- Smoke test initial de l'endpoint de santé.
- Cluster MinIO distribué à quatre nœuds avec erasure coding.
- Réseau Docker dédié et volumes persistants séparés par nœud.
- Healthchecks et ports de test distincts pour chaque nœud.
- Procédure de panne, redémarrage et guérison du cluster.
- Gateway Nginx devant le cluster avec upstream équilibré sur quatre nœuds.
- Certificats TLS auto-signés de développement pour `s3.localhost` et `console.localhost`.
- Redirection HTTP vers HTTPS, rate limiting, timeouts et taille maximale d’upload.
- Ports directs des nœuds MinIO retirés de l’exposition hôte.
- Image MinIO migrée vers Chainguard après le retrait des anciennes images communautaires sur Docker Hub et Quay.
- Images de service et images de base figées par digest pour des déploiements reproductibles.
- Résolution DNS dynamique Nginx pour suivre les IP Docker après la recréation de conteneurs MinIO.
- README et runbook alignés sur les ports locaux, les commandes Make et les prérequis `mc`.
- Buckets `documents`, `media`, `logs` et `backups` avec accès anonyme désactivé.
- Politiques IAM de moindre privilège et comptes dédiés pour les applications, l’audit et les sauvegardes.
- Versionnage et règles ILM configurés par un script de provisioning idempotent.
- Cible MinIO indépendante `minio-backup` avec volume séparé.
- Service `backup` basé sur rclone/restic, dépôt chiffré, rétention 7/4/6 et contrôle d’intégrité.
- Planification cron configurable et statut de dernière sauvegarde au format texte/Prometheus.
- Restauration manuelle d’un snapshot via `restore.sh`.
- Test automatisé de restauration avec données témoins, checksums, RTO/RPO et résultat `PASS/FAIL`.
- Stack de supervision Prometheus avec collecte des quatre nœuds MinIO.
- Règles d’alerte pour nœud indisponible, capacité faible et sauvegarde absente ou en échec.
- Dashboard Grafana provisionné automatiquement avec la datasource Prometheus.
- Exporter HTTP du statut de sauvegarde pour rendre `last_backup.prom` exploitable par Prometheus.
- Makefile avec commandes de cycle de vie, sauvegarde, restauration et validation.
- Suite de tests Bash reproductibles pour smoke test, politiques, accès anonyme, versionnage, sauvegarde, restauration et failover.
- Initialisation automatique des buckets et utilisateurs avant les tests fonctionnels.
- Workflows GitHub Actions v0.8 pour lint ShellCheck/yamllint/Hadolint, validation Compose, lint OpenAPI et intégration Docker.
- Contrat OpenAPI 3 pour les opérations S3 utilisées, les endpoints de santé MinIO et les métriques Prometheus.

### Limites connues

- La validation Docker complète est exécutée par le workflow GitHub Actions `.github/workflows/v06-restore.yml`; une exécution locale reste possible avec Docker Compose v2.
- La validation Docker complète dépend de GitHub Actions ou d'un environnement local équipé de Docker Compose v2.

## [0.1.0] - À venir

Première release après validation du critère v0.1.
