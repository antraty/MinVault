# 🛣️ ROADMAP — MinVault

> Feuille de route **produit et développement** : quelles fonctionnalités sont ajoutées, dans quel ordre, et à quelle version.
> Elle complète le [`TODO.md`](TODO.md) (tâches détaillées, veille, publication, branding), mais ici on ne parle que de **développement et de fonctionnalités**.

**Légende :** 🔴 indispensable (livrable minimal) · 🟠 important · 🟢 bonus · ✅ fait · 🚧 en cours · ⏳ à faire

---

## 🗺️ Vue d'ensemble des versions

```
v0.1 ──▶ v0.2 ──▶ v0.3 ──▶ v0.4 ──▶ v0.5 ──▶ v0.6 ──▶ v1.0 ──▶ v1.1 ──▶ v1.2 ──▶ v2.0
Socle   Cluster  Accès    Données  Backup   Restore  Supervi- Release  Sécurité  Réplica-  Orchestration
MinIO   + HA     TLS      sécurisées planifiée testée  sion     stable   avancée   tion      & Cloud native
└────────────── LIVRABLE MINIMAL (50 h) ─────────────┘
```

| Version | Nom de code | Theme | Priorite | Statut |
|---|---|---|---|---|
| v0.1 | Socle | MinIO mono-noeud + outils clients | indispensable | fait |
| v0.2 | Cluster | Cluster distribue 4 noeuds | indispensable | fait |
| v0.3 | Gateway | Nginx, TLS, point d entree unique | indispensable | fait |
| v0.4 | Coffre | Buckets, utilisateurs, politiques | indispensable | fait |
| v0.5 | Filet | Sauvegarde planifiee restic + rclone | indispensable | fait |
| v0.6 | Preuve | Restauration et test automatise | indispensable | fait |
| v0.7 | Vigie | Supervision Prometheus / Grafana | important | fait |
| v0.8 | Qualite | Tests, CI, documentation API | important | fait |
| v1.0 | Stable | Premiere version complete | indispensable | fait |
| v1.1 | Forteresse | Securite avancee | bonus | ✅ fait |
| v1.2 | Miroir | Replication hors site | bonus | ✅ fait |
| v1.3 | Portail | Service applicatif FastAPI | bonus | a faire |
| v2.0 | Cloud native | Kubernetes / IaC / SSO | bonus | a faire |

---

## 🔴 v0.1 — Socle : MinIO mono-nœud

**Objectif :** disposer d'un stockage S3 fonctionnel et maîtriser les outils clients.

**Fonctionnalités**
- Conteneur MinIO unique avec volume persistant
- Console web d'administration accessible
- Client `mc` configuré (alias, commandes de base)
- Opérations S3 de base : créer un bucket, envoyer, lister, télécharger, supprimer un objet
- Compatibilité vérifiée avec `aws-cli` et `boto3`
- URL pré-signées (partage temporaire d'un objet)

**Livrables techniques**
- `docker-compose.yml` initial (1 service)
- `.env.example`
- `docs/runbook.md` (commandes de base)

**Critère de validation :** un fichier est envoyé et récupéré via console, `mc`, `aws-cli` et SDK Python.

---

## 🔴 v0.2 — Cluster : haute disponibilité

**Objectif :** passer d'un nœud unique à un cluster tolérant aux pannes.

**Fonctionnalités**
- Cluster MinIO distribué de 4 nœuds
- *Erasure coding* (données + parité)
- Healthchecks sur chaque nœud
- Réseau Docker dédié et volumes nommés par nœud
- Guérison automatique (*healing*) après redémarrage d'un nœud
- Versions d'images figées

**Livrables techniques**
- `docker-compose.yml` avec ancres YAML (`x-minio-common`)
- Procédure de test de panne dans le runbook

**Critère de validation :** avec 1 nœud arrêté, lecture et écriture restent possibles ; le nœud revient et se resynchronise.

---

## 🔴 v0.3 — Gateway : Nginx et TLS

**Objectif :** exposer le service de façon sécurisée via un point d'entrée unique.

**Fonctionnalités**
- Reverse proxy **Nginx** devant le cluster
- Répartition de charge entre les 4 nœuds
- HTTPS obligatoire (certificats auto-signés en dev) + redirection HTTP → HTTPS
- Sous-domaines distincts : API S3 et console
- Gestion des gros fichiers (taille max, timeouts, buffering)
- Limitation de débit (rate limiting)
- Fermeture des ports directs des nœuds MinIO

**Livrables techniques**
- `nginx/nginx.conf`
- `scripts/gen-certs.sh`

**Critère de validation :** `aws-cli` et la console fonctionnent en HTTPS ; un nœud en panne n'interrompt pas le service.

---

## 🔴 v0.4 — Coffre : buckets sécurisés et versionnage

**Objectif :** organiser et protéger les données.

**Fonctionnalités**
- Buckets par usage : `documents`, `media`, `logs`, `backups`
- **Utilisateurs et groupes** dédiés (le compte root n'est plus utilisé au quotidien)
- **Politiques d'accès** à moindre privilège (lecture seule, lecture/écriture par bucket)
- Suppression de tout accès anonyme
- **Versionnage** activé sur les buckets
- Restauration d'une version précédente / annulation d'une suppression
- **Règles de cycle de vie** : expiration des anciennes versions, nettoyage des uploads incomplets
- Script d'initialisation **idempotent**

**Livrables techniques**
- `minio/policies/*.json`
- `minio/init.sh`

**Critère de validation :** `app-media` ne peut pas lire `documents` ; un objet supprimé est récupérable ; accès anonyme refusé (403).

---

## 🔴 v0.5 — Filet : sauvegarde planifiée

**Objectif :** disposer d'une copie indépendante, chiffrée et automatique.

**Fonctionnalités**
- Cible de sauvegarde indépendante (`minio-backup` ou disque externe)
- Utilisateur `backup-agent` en lecture seule sur les sources
- Synchronisation avec **rclone**
- Snapshots **restic** : chiffrés, dédupliqués, incrémentaux
- Politique de rétention (7 jours / 4 semaines / 6 mois)
- Vérification d'intégrité (`restic check`)
- Planification **cron** (quotidienne par défaut)
- Journalisation et code de retour exploitable
- Exposition du statut de la dernière sauvegarde

**Livrables techniques**
- `backup/Dockerfile`, `backup/backup.sh`, `backup/crontab`

**Critère de validation :** une sauvegarde automatique s'exécute chaque nuit ; la seconde exécution est incrémentale (beaucoup plus rapide).

---

## 🔴 v0.6 — Preuve : restauration testée

**Objectif :** démontrer que les sauvegardes sont réellement exploitables.

**Fonctionnalités**
- Restauration manuelle d'un snapshot (fichier, bucket entier, point dans le temps)
- **Test de restauration automatisé** : données témoins → sauvegarde → destruction → restauration → comparaison de checksums (PASS/FAIL)
- Scénario de **sinistre total** (reconstruction du cluster depuis la sauvegarde)
- Mesure du **RTO** et du **RPO**

**Livrables techniques**
- `backup/restore.sh`, `backup/restore-test.sh`
- Procédure dans `docs/runbook.md`

**Critère de validation :** le test affiche `RESULT: PASS` avec des checksums identiques.

**Validation réalisée :** le workflow GitHub Actions [`v0.6 restore verification`](.github/workflows/v06-restore.yml) démarre la pile Docker Compose, provisionne les buckets, exécute le test de restauration, vérifie `restic check` et contrôle le statut persistant `result=PASS`.

> 🎯 **Jalon : livrable minimal atteint** (cluster, buckets sécurisés, sauvegarde planifiée, test de restauration).

---

## 🟠 v0.7 — Vigie : supervision et alertes

**Objectif :** observer la santé du système et être prévenu des incidents.

**Fonctionnalités**
- Collecte des métriques MinIO par **Prometheus**
- Tableaux de bord **Grafana** : nœuds en ligne, capacité, requêtes/s, erreurs, trafic, latence
- Alertes de base :
  - nœud hors ligne
  - disque rempli à plus de 80 %
  - dernière sauvegarde trop ancienne (> 26 h)
- *(Optionnel)* Alertmanager vers e-mail ou Telegram
- Dashboards provisionnés automatiquement (pas de configuration manuelle)

**Livrables techniques**
- `monitoring/prometheus.yml`, `monitoring/alerts.yml`, `monitoring/grafana/`
- `monitoring/backup-exporter/`
- `.github/workflows/v07-monitoring.yml`

**Critère de validation :** arrêter un nœud déclenche l'alerte correspondante.

**Validation réalisée :** Prometheus, Grafana, le dashboard provisionné, l’exporter du statut de sauvegarde et les quatre règles d’alerte sont implémentés. Le workflow Docker [v0.7 monitoring verification](https://github.com/antraty/MinVault/actions/runs/44509447568) a validé les quatre cibles MinIO, `minvault_backup_success`, Grafana et les règles d’alerte.

---

## 🟠 v0.8 — Qualité : tests, CI et documentation d'API

**Objectif :** fiabiliser le projet et le rendre reproductible.

**Fonctionnalités**
- `Makefile` : `up`, `down`, `init`, `test`, `backup`, `restore-test`
- Suite de tests : smoke test, droits d'accès, accès anonyme, versionnage, sauvegarde, restauration, panne de nœud
- Intégration continue (shellcheck, yamllint, hadolint, validation Compose)
- Documentation **OpenAPI 3** : opérations S3 utilisées, endpoints de santé et de métriques, authentification SigV4
- *(Recommandé)* page Swagger UI publiée

**Livrables techniques**
- `tests/`, `.github/workflows/ci.yml`, `docs/openapi-s3.yaml`

**Critère de validation :** `make test` exécute toute la suite avec succès ; la CI est verte.

**Validation réalisée :** la suite `make test` et les contrôles ShellCheck, yamllint, Hadolint, Compose et OpenAPI sont verts dans les workflows GitHub Actions [`v0.8 quality integration`](https://github.com/antraty/MinVault/actions/runs/44511009196) et [`quality checks`](https://github.com/antraty/MinVault/actions/runs/44511009219). Le contrat OpenAPI 3 couvre les opérations S3 utilisées, la santé MinIO et les métriques Prometheus.

---

## 🔴 v1.0 — Stable : première version publique

**Objectif :** une version complète, reproductible et documentée.

**Contenu**
- Tout ce qui précède (v0.1 à v0.8) intégré et cohérent
- Déploiement *from scratch* en suivant uniquement le README
- Aucun secret dans l'historique Git
- Images Docker figées
- Release GitHub `v1.0.0` avec notes de version
- Démonstration complète (live + vidéo de secours)

**Critère de validation :** un tiers déploie le projet en moins de 15 minutes à partir du README.

**Jalon rouvert.** Trois éléments restent à valider :

- Tag Git `v1.0.0` pointant vers un commit précis de `manus`.
- Release GitHub `v1.0.0` avec les notes du changelog.
- Déploiement sur un environnement vierge en moins de 15 minutes par une personne extérieure à l'équipe, en suivant uniquement le README.

---

## 🟢 v1.1 — Forteresse : sécurité avancée

**Statut :** ✅ Terminé

**Fonctionnalités livrées**
- **Object Lock** (WORM) en mode Compliance sur `backups-immutable` : protection contre la suppression et les ransomwares
- **Chiffrement au repos** (`SSE-S3`) par défaut sur tous les buckets du cluster et `minio-backup`, avec clé maître statique `MINIO_KMS_SECRET_KEY` en *forward-only*
- **Journal d'audit interne** (`audit-receiver`) pour les accès S3 du cluster et de `minio-backup`, avec rotation quotidienne gzip, rétention 90 jours, plafond 1 GiB, métriques Prometheus et alerte `AuditJournalNearCap`
- **Rotation en place des credentials de service** (`scripts/rotate-credential.sh`) pour les 5 comptes (`app-docs`, `app-media`, `app-logs`, `auditeur`, `backup-agent`) avec mise à jour atomique de `.env`
- **Analyse des images Docker** (Trivy) et **détection de secrets** (Gitleaks) dans la CI (`.github/workflows/security.yml`)
- **Durcissement Nginx** (en-têtes de sécurité, TLS moderne) et dépôt restic chiffré

**Implémenté et testé dans ce dépôt :**
- Bucket `backups-immutable` avec rétention Compliance par défaut (`tests/test_object_lock.sh`).
- Chiffrement SSE-S3 par défaut validé sur le cluster et `minio-backup` (`tests/test_sse.sh`, `docs/adr/0001-sse-s3-static-key-forward-only.md`).
- Récepteur d'audit interne `audit-receiver` validé de bout en bout avec persistance après redémarrage (`tests/test_audit.sh`, `docs/adr/0002-audit-trail-self-hosted-best-effort.md`).
- Rotation des 5 credentials de service validée en CI avec rejet explicite de l'ancien secret, acceptation du nouveau via S3 et cycle `backup` réussi (`tests/test_credential_rotation.sh`, `docs/adr/0003-rotation-in-place-maintenance-window.md`).
- Durcissement Nginx, scans Gitleaks/Trivy et workflow `.github/workflows/v11-forteresse.yml` au vert.

**Critères de validation :**
- [x] Une tentative de suppression d'une sauvegarde verrouillée sur `backups-immutable` est refusée (`tests/test_object_lock.sh`).
- [x] Tout nouvel objet écrit sur le cluster et `minio-backup` est chiffré en SSE-S3 (`AES256`) par défaut (`tests/test_sse.sh`).
- [x] Les opérations S3 sur le cluster et `minio-backup` sont enregistrées dans `audit-receiver` et survivent au redémarrage (`tests/test_audit.sh`).
- [x] Chaque rotation de l'un des 5 credentials de service rejette l'ancien secret, valide le nouveau et préserve le fonctionnement de `backup` (`tests/test_credential_rotation.sh`).
- [x] Les checks CI associés (`.github/workflows/v11-forteresse.yml`, `.github/workflows/security.yml`) passent au vert.

---

## 🟢 v1.2 — Miroir : réplication et copie hors site

**Statut :** ✅ Terminé

**Fonctionnalités livrées**
- **Moteur miroir autonome (`backup/mirror.sh`)** : découplé de `backup.sh` (verrou dédié, appel automatique en fin de sauvegarde quotidienne après validation du statut `restic`, exécution à la demande, planification séparée optionnelle via `MIRROR_CRON`, sortie `0` en no-op si `MIRROR_ENDPOINT` est vide)
- **Support multi-cibles S3 (`rclone`)** : `MIRROR_PROVIDER`, `MIRROR_REGION`, `MIRROR_BUCKETS` et identifiants dédiés `MIRROR_ACCESS_KEY` / `MIRROR_SECRET_KEY` pour un second MinIO (Site B), Backblaze B2 (S3-compatible) ou Wasabi
- **Résilience aux échecs partiels et observabilité** : poursuite sur tous les buckets configurés, statut `/status/last_mirror.prom` relayé par `backup-exporter` (omis si absent pour éviter tout faux positif), conservation de `minvault_mirror_last_success_timestamp_seconds` en cas d'erreur, alertes `MinIOMirrorFailed` et `MinIOMirrorLagHigh` dans `monitoring/alerts.yml`
- **Simulation Site B, test de basculement et restauration** : profil Compose optionnel `site-b` (`minio-site-b`), scénario E2E `tests/test_mirror.sh` et workflow CI `.github/workflows/v12-miroir.yml`
- **Documentation stratégie 3-2-1** : matrice 3-2-1, exemples `.env.example` (Site B MinIO, Backblaze B2, Wasabi), rappels SSE/TLS/`restic` et procédure de bascule/restauration dans `docs/runbook.md`

**Implémenté et testé dans ce dépôt :**
- Découplage miroir, gestion des échecs partiels et métriques `/status/last_mirror.prom` (`backup/mirror.sh`, `backup/backup.sh`, `backup/entrypoint.sh`).
- Exposition conditionnelle dans `monitoring/backup-exporter/exporter.py` et règles `MinIOMirrorFailed` / `MinIOMirrorLagHigh` dans `monitoring/alerts.yml`.
- Service optionnel `minio-site-b` (profil Compose `site-b`), test E2E de réplication, conservation après suppression, failover total Site A et restauration vérifiée par SHA-256 (`tests/test_mirror.sh`), plus workflow CI `.github/workflows/v12-miroir.yml`.

**Critères de validation :**
- [x] Un objet écrit sur Site A (chiffré SSE-S3) est répliqué sur Site B et reste lisible avec son empreinte SHA-256 lorsque les 4 nœuds de Site A sont arrêtés (`tests/test_mirror.sh`).
- [x] La suppression d'un objet sur Site A préserve sa copie sur Site B après un nouveau cycle miroir (`tests/test_mirror.sh`).
- [x] Après redémarrage et retour en santé de Site A et Nginx, les objets sont restaurés depuis Site B avec contrôle SHA-256 et SSE-S3 (`tests/test_mirror.sh`).
- [x] Prometheus expose `minvault_mirror_success`, `minvault_mirror_last_success_timestamp_seconds` et charge `MinIOMirrorFailed` et `MinIOMirrorLagHigh` (`.github/workflows/v12-miroir.yml`).

---

## 🟢 v1.3 — Portail : service applicatif

**Statut :** ✅ Terminé

**Fonctionnalités livrées**
- **Identité dédiée `app-portal` et rotation à 6 comptes** : politique `minio/policies/rw-portal.json` sans droit de suppression, provisioning automatique et rotation via `scripts/rotate-credential.sh` (`api` recréé automatiquement).
- **API FastAPI et interface Jinja2 (`/ui`)** : authentification HTTP Basic en temps constant, liste paginée, URL pré-signées SigV4 sur l'hôte public, upload streamé avec plafond `413`, historique des versions et restauration non destructive, garde CSRF sur `POST /ui/*`.
- **Exposition TLS, observabilité et contrats** : vhost `portal.localhost`, conteneur non-root `read_only`, job Prometheus `portal` et alertes `MinIOPortalDown` / `MinIOPortalErrorRateHigh`, contrat portail `api/openapi.yaml` vérifié sans dérive et contrat S3 `docs/openapi-s3.yaml`.

**Critères de validation :**
- [x] Un utilisateur envoie un fichier, le modifie, puis restaure l'ancienne version depuis l'API ou l'interface sans supprimer l'historique (`tests/test_portal.sh`, `.github/workflows/v13-portail.yml`).
- [x] Tests unitaires mockés (`pytest` + `Stubber`), `py_compile`, Redocly et dérive OpenAPI validés en CI.

---

## 🟢 v2.0 — Cloud native

**Fonctionnalités possibles**
- Déploiement **Kubernetes** (opérateur MinIO, Helm)
- **Infrastructure as Code** (Terraform / Ansible)
- **SSO / OIDC** (Keycloak)
- Sauvegardes via CronJob Kubernetes
- Benchmarks de performance (`warp`) et plan de capacité
- Alertmanager complet + astreinte simulée

---

## 🔗 Dépendances entre fonctionnalités

```
MinIO mono-nœud ─▶ Cluster ─▶ Nginx/TLS ─▶ Politiques & versionnage ─▶ Sauvegarde ─▶ Restauration
                                    │                                        │
                                    └────────────▶ Supervision ◀─────────────┘
                                                        │
                                              Tests / CI / OpenAPI ─▶ v1.0
                                                        │
                                  ┌─────────────────────┼─────────────────────┐
                                  ▼                     ▼                     ▼
                           Sécurité avancée      Réplication hors site   Portail FastAPI
                                  └─────────────────────┬─────────────────────┘
                                                        ▼
                                                   Cloud native
```

---

## ⚖️ Principes de priorisation

1. **Données d'abord** : stockage fiable avant les fonctionnalités annexes.
2. **Sécurité par défaut** : pas d'accès anonyme, moindre privilège, TLS dès v0.3.
3. **Pas de sauvegarde sans restauration** : v0.5 et v0.6 vont toujours ensemble.
4. **Chaque version est démontrable** : un critère de validation clair, testable.
5. **Le bonus ne commence qu'après la v1.0.**

---

## 📝 Journal des versions (à compléter au fil du projet)

| Version | Date | Changements principaux |
|---------|------|------------------------|
| v0.1 | 2026-11-19 | Socle Compose MinIO mono-nœud, volume persistant, configuration `.env.example`, runbook et smoke test initial. |
| v0.2 | 2026-11-19 | Cluster MinIO distribué à quatre nœuds, erasure coding, réseau dédié, volumes séparés et procédure de failover. |
| v0.3 | 2026-11-19 | Gateway Nginx, HTTPS local, routage API/console, rate limiting et fermeture des ports directs MinIO. |
| v0.4 | 2026-11-19 | Buckets sécurisés, utilisateurs dédiés, politiques IAM, versionnage, règles ILM et provisioning idempotent. |
| v0.5 | 2026-11-19 | Cible MinIO indépendante, synchronisation rclone, dépôt restic chiffré, rétention, check, cron et statut de run. |
| v0.6 | 2026-11-19 | Restauration manuelle, test témoins/checksums, destruction contrôlée, mesures RTO/RPO, statut PASS/FAIL persistant et validation CI Docker. |
| v0.7 | 2026-11-19 | Prometheus, Grafana, dashboard provisionné, exporter du statut de sauvegarde, règles d’alerte et validation CI Docker. |
| v0.8 | 2026-11-19 | Makefile, suite de tests reproductibles, CI ShellCheck/yamllint/Hadolint/Compose/OpenAPI et contrat OpenAPI 3 validés par GitHub Actions. |
| v1.0 | _à compléter_ | |
| v1.1 | 2026-12-07 | Forteresse : Object Lock Compliance, chiffrement SSE-S3 par défaut (cluster + `minio-backup`), récepteur d'audit interne (`audit-receiver`) avec métriques/alerte Prometheus, rotation des 5 credentials de service, scans Gitleaks/Trivy et CI bout en bout. |
| v1.2 | 2026-12-07 | Miroir : script miroir autonome (`backup/mirror.sh`) multi-cibles S3 avec gestion des échecs partiels, métriques/alertes Prometheus (`MinIOMirrorFailed`, `MinIOMirrorLagHigh`), profil Compose `site-b`, test E2E de failover/restauration (`tests/test_mirror.sh`), workflow CI `v12-miroir.yml` et documentation 3-2-1. |
| v1.3 | 2026-12-07 | Portail : identité `app-portal`, rotation à 6 comptes, API FastAPI durcie (liste, URL pré-signées, upload streamé `413`, versions, restauration non destructive), UI Jinja2 protégée CSRF/XSS, job Prometheus + alertes, contrats OpenAPI (`api/openapi.yaml`, `docs/openapi-s3.yaml`), E2E `tests/test_portal.sh` et CI `v13-portail.yml`. |

> 💡 Chaque version doit correspondre à un **tag Git** (`v0.1.0`, `v0.2.0`…) et à une entrée dans un fichier `CHANGELOG.md` (format *Keep a Changelog*).
