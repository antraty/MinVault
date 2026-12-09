# MinVault — Déploiement Site B (Miroir sur un 2ᵉ PC)

Ce dossier contient le strict nécessaire pour déployer une cible de réplication **Site B** sur une deuxième machine (PC 2), indépendante du cluster principal (PC 1).

## Méthode rapide (recommandée)

Sur le **PC 1**, exécutez l'assistant interactif à la racine du dépôt MinVault :

```bash
./minvault mirror
```

Choisissez **2) 2ᵉ PC** (ou **1) Local** pour tester sur la même machine avec `make site-b-up`). L'assistant génère automatiquement :
- `backup/mirror-config/mirror.env` sur le PC 1 (pris en compte **à chaud**, sans `make down` / `make up`) ;
- `site-b/.env` et l'archive `site-b-bundle.tar.gz` prêts à copier sur le PC 2 :

```bash
scp site-b-bundle.tar.gz utilisateur@<IP_PC2>:~/
# Puis sur le PC 2 :
tar xzf site-b-bundle.tar.gz && cd site-b && docker compose up -d
```

Commandes utiles sur le PC 1 : `./minvault mirror-run` (lancer une copie), `./minvault mirror-status` (voir l'état), `./minvault mirror` (modifier la configuration).

---

## Méthode manuelle

### 1. Sur le PC 2 (récepteur du miroir)

1. Copier ce dossier `site-b/` sur le PC 2.
2. Créer le fichier `.env` à partir de `.env.example` et choisir un secret fort :
   ```bash
   cp .env.example .env
   nano .env
   ```
3. Démarrer le serveur MinIO Site B :
   ```bash
   docker compose up -d
   ```
4. Vérifier que le port `9000` (API S3) est joignable depuis le PC 1 (pare-feu LAN ou VPN Tailscale/WireGuard).
   La console web de PC 2 est accessible sur `http://<IP_PC2>:9001`.

## 2. Sur le PC 1 (cluster principal Site A)

Dans le fichier `.env` à la racine du dépôt MinVault, renseigner l’adresse du PC 2 et les mêmes identifiants :

```env
MIRROR_ENDPOINT=http://<IP_PC2>:9000
MIRROR_PROVIDER=Minio
MIRROR_REGION=us-east-1
MIRROR_BUCKET_PREFIX=minvault
MIRROR_BUCKETS="documents media logs"
MIRROR_ACCESS_KEY=site-b-mirror
MIRROR_SECRET_KEY=<MEME_SECRET_QUE_SITE_B_SECRET_KEY>

# Optionnel : fréquence automatique (ex. toutes les 30 minutes)
MIRROR_CRON="*/30 * * * *"
```

Puis recharger le service `backup` et lancer un premier miroir de test :

```bash
docker compose up -d backup
docker compose exec backup /usr/local/bin/mirror.sh
```
