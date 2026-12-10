# Contribution communautaire — réponse préparée

> **Brouillon local non publié.** Ce texte prépare une réponse de type Stack Overflow. Il n'a pas été envoyé sur un forum et ne constitue pas une preuve de contribution externe.

## Question envisagée

**Comment sauvegarder un bucket MinIO avec rclone et restic sans confondre synchronisation et sauvegarde ?**

J'ai un serveur MinIO compatible S3. Je veux copier les objets vers un dépôt chiffré et pouvoir retrouver une ancienne version après une suppression accidentelle. Est-ce que `rclone sync` suffit ?

## Réponse préparée

`rclone sync` seul n'est pas un historique de sauvegardes : il rend la destination identique à la source et peut donc propager les suppressions. Pour garder des états antérieurs, on peut l'utiliser pour alimenter un répertoire de staging, puis créer des snapshots restic dans un dépôt distinct.

Exemple simplifié, à adapter à vos remotes et à vos secrets :

```sh
# Le remote source doit être en lecture seule si possible.
rclone sync minio:documents /staging/documents --checksum --dry-run
rclone sync minio:documents /staging/documents --checksum

# Initialiser le dépôt une seule fois. RESTIC_REPOSITORY et RESTIC_PASSWORD
# doivent venir de variables protégées, pas d'un dépôt Git.
restic init
# Pour les sauvegardes suivantes, ne pas relancer restic init.
restic backup /staging --tag minio
restic check
```

`--dry-run` permet de vérifier les suppressions que la synchronisation prévoit. Après validation, le vrai `sync` peut supprimer dans le staging les fichiers qui ont disparu du bucket ; les snapshots restic précédents restent récupérables tant qu'ils n'ont pas été supprimés par la politique de rétention. Le dépôt restic doit utiliser une cible indépendante du bucket source et, idéalement, être situé sur un autre hôte ou site. Un dépôt stocké sur le même cluster ne protège pas contre la perte de ce cluster.

Pour couvrir la chaîne, je planifierais aussi la rétention (`restic forget` selon les besoins), une vérification (`restic check`) et un essai de restauration régulier. Une sauvegarde qui n'a jamais été restaurée n'a pas encore prouvé qu'elle est exploitable.

## Références consultées pour préparer la réponse

- [Documentation rclone `sync`](https://rclone.org/commands/rclone_sync/) — la destination est modifiée pour correspondre à la source ; les suppressions sont possibles.
- [Documentation rclone S3](https://rclone.org/s3/) — configuration S3 et options de synchronisation.
- [Documentation restic : stockage S3 compatible](https://restic.readthedocs.io/en/stable/030_preparing_a_new_repo.html#s3-compatible-storage) — dépôt restic sur un service compatible S3.

## Pour en faire une vraie contribution

Pour publier cette réponse, il faut trouver une question réelle et encore pertinente, vérifier qu'une réponse similaire n'existe pas déjà, adapter le texte, puis ajouter ici le lien public et la date. Tant que ce n'est pas fait, le document reste un brouillon local.
