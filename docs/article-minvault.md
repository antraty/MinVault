# MinVault : construire un stockage S3 privé avec sauvegardes vérifiables

> **État : brouillon de publication.** Ce fichier est prêt à être relu et publié sur le blog de l'école, Dev.to ou une autre plateforme. Il ne constitue pas une preuve de publication externe.

## Pourquoi MinVault ?

Les applications produisent des documents, médias, journaux et sauvegardes. MinVault montre comment fournir une API objet compatible S3 depuis une infrastructure maîtrisée, tout en limitant les accès et en rendant la restauration vérifiable.

## Une architecture accessible à étudier

Le projet assemble MinIO en cluster Docker Compose, Nginx pour l'accès TLS, des politiques IAM par usage, un portail web pour les fichiers et les versions, Prometheus et Grafana pour la supervision. Le dépôt comprend aussi une instance de sauvegarde séparée dans le compose et des scripts restic/rclone.

Le versionnage protège contre certaines erreurs utilisateur, mais ce n'est pas une sauvegarde. Une copie indépendante permet de couvrir d'autres scénarios ; restic chiffre et déduplique les snapshots tandis que rclone assure l'accès et la synchronisation avec la cible S3.

## La restauration comme contrôle

Une sauvegarde n'est utile que si elle peut être restaurée. Le script `backup/restore-test.sh` automatise un jeu d'essai, la sauvegarde, la restauration et une comparaison d'intégrité. Le résultat attendu est `PASS`. Le test doit être exécuté dans un environnement local configuré ; ce document ne prétend pas qu'un nouvel essai a été lancé.

## Limites à garder en tête

Le déploiement local sur un seul hôte ne protège pas contre la perte de cet hôte. Une cible « secondaire » sur la même machine n'est pas un vrai site distant. Les certificats de développement ne conviennent pas à Internet. Enfin, les fonctionnalités et licences des composants évoluent : vérifier la documentation amont avant tout usage de production.

## Pour reproduire

Consulter le [README du dépôt](../README.md), préparer `.env` à partir de `.env.example`, démarrer la stack et vérifier les services. La vidéo incluse montre le cluster, le portail, la console, Grafana et le parcours de sauvegarde/restauration : [`docs/video/minvault-demo.mp4`](video/minvault-demo.mp4).

**Publication : à faire.** Ajouter ici le lien public une fois l'article effectivement publié.
