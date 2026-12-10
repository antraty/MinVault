# Rotation en place des credentials de service, déclenchée par l'opérateur

Statut : accepté — 2026-11-26

## Contexte

v1.1 doit fournir une procédure de rotation des credentials qui reste synchronisée avec les consommateurs. L'hypothèse initiale selon laquelle MinIO ne permettait pas de modifier le secret d'un utilisateur a été réfutée par un test sur la version utilisée (`RELEASE.2026-11-16T00-11-40Z`) : `mc admin user add` remplace le secret d'une identité existante en place, l'ancien secret est refusé, le nouveau fonctionne et les politiques attachées sont conservées. La rotation ne nécessite donc ni suppression ni recréation de l'utilisateur.

## Décision

Mettre à jour en place le secret des six credentials de service (`app-docs`, `app-media`, `app-logs`, `auditeur`, `backup-agent`, `app-portal`), réécrire atomiquement `.env`, puis redémarrer le consommateur concerné pour qu'il relise son secret. La courte interruption correspond à la synchronisation du consommateur, pas à une limitation de MinIO ni à une recréation du compte. Les noms d'utilisateurs et leurs politiques restent stables. Le script est **déclenché par l'opérateur**, jamais planifié; la cadence recommandée (90 jours) vit dans le runbook. Un verrou empêche deux rotations concurrentes, et aucun ancien secret n'est conservé : un échec se rattrape en relançant la rotation.

Sont explicitement **hors rotation** : les comptes root (désormais hors du dispositif puisque `api` s'authentifie avec `app-portal`), `RESTIC_PASSWORD` (cérémonie manuelle) et la clé maître SSE (immuable par conception).

## Options écartées

- **Recouvrement sans coupure** (nouvel utilisateur daté, bascule, suppression de l'ancien) : aucune indisponibilité, mais les noms d'utilisateurs se mettent à tourner et le provisioning idempotent doit apprendre les générations — beaucoup de machinerie pour quelques secondes.
- **Rotation planifiée automatiquement** : contredit la contrainte selon laquelle aucun changement de clé ne peut avoir lieu sans synchroniser les consommateurs.
- **Sauvegarde de l'ancien `.env`** : l'ancien secret est déjà mort ; le conserver ne sert qu'à laisser un secret crédible sur le disque.

## Conséquences

- Chaque rotation provoque quelques secondes d'indisponibilité pour le credential concerné.
- Quatre des six credentials (`app-docs`, `app-media`, `app-logs`, `auditeur`) n'ont aucun consommateur dans la pile : le test joue leur rôle et le runbook le dit, tandis que `backup` (`backup-agent`) et `api` (`app-portal`) sont arrêtés puis recréés par le script.
- Les comptes root sont hors du dispositif puisque `api` ne les utilise plus.
