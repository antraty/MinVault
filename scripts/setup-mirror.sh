#!/usr/bin/env bash
#
# Assistant de configuration et d'activation du miroir MinVault (Site B / Cloud S3).
# Écrit la configuration à chaud dans backup/mirror-config/mirror.env (sans
# nécessiter de `make down && make up`).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

MIRROR_DIR="${ROOT_DIR}/backup/mirror-config"
MIRROR_ENV="${MIRROR_DIR}/mirror.env"
ROOT_ENV="${ROOT_DIR}/.env"
SITE_B_ENV="${ROOT_DIR}/site-b/.env"

MODE=""
ENDPOINT=""
PROVIDER=""
REGION=""
PREFIX="minvault"
ACCESS_KEY=""
SECRET_KEY=""
CRON_EXPR=""
NON_INTERACTIVE=0
RUN_TEST=1

usage() {
  cat <<'EOF'
Usage: ./scripts/setup-mirror.sh [options]

Modes:
  --mode local     Activer le miroir local (profil Compose site-b sur cette machine)
  --mode remote    Configurer un 2ᵉ PC Site B (génère aussi site-b/.env + archive)
  --mode cloud     Configurer un stockage S3 distant (Backblaze B2, Wasabi, S3)
  --mode disable   Désactiver le miroir à chaud (sans redémarrer les conteneurs)
  --mode status    Afficher la configuration et le dernier état du miroir

Options:
  --endpoint URL       URL ou IP[:port] du serveur cible
  --provider NOM       Provider rclone (Minio, Other, Wasabi, AWS)
  --region REGION      Région S3 (défaut: us-east-1)
  --prefix PREFIX      Préfixe des buckets miroir (défaut: minvault)
  --access-key CLE     Clé d'accès miroir (générée automatiquement si omise)
  --secret-key SECRET  Clé secrète miroir (générée automatiquement si omise)
  --cron "EXPR"        Planification cron optionnelle (ex: "*/30 * * * *")
  --no-test            Ne pas exécuter mirror.sh à la fin
  --non-interactive    Ne poser aucune question (utilise les défauts/flags)
  -h, --help           Afficher cette aide
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) MODE="${2:-}"; shift 2 ;;
    --endpoint) ENDPOINT="${2:-}"; shift 2 ;;
    --provider) PROVIDER="${2:-}"; shift 2 ;;
    --region) REGION="${2:-}"; shift 2 ;;
    --prefix) PREFIX="${2:-}"; shift 2 ;;
    --access-key) ACCESS_KEY="${2:-}"; shift 2 ;;
    --secret-key) SECRET_KEY="${2:-}"; shift 2 ;;
    --cron) CRON_EXPR="${2:-}"; shift 2 ;;
    --no-test) RUN_TEST=0; shift ;;
    --non-interactive) NON_INTERACTIVE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) printf 'Option inconnue: %s\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
done

gen_secret() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 24
  else
    LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 48
  fi
}

read_env_var() {
  local file="$1" key="$2"
  [[ -f "$file" ]] || return 0
  awk -F= -v k="$key" '
    $0 ~ "^" k "=" {
      val = substr($0, index($0, "=") + 1)
      gsub(/^["'\'']|["'\'']$/, "", val)
      print val
      exit
    }
  ' "$file"
}

upsert_env_var() {
  local file="$1" key="$2" value="$3"
  local tmp
  tmp="$(mktemp)"
  if [[ -f "$file" ]]; then
    awk -v k="$key" -v v="$value" '
      BEGIN { updated = 0 }
      $0 ~ "^#?[[:space:]]*" k "=" && updated == 0 {
        print k "=" v
        updated = 1
        next
      }
      { print }
      END {
        if (updated == 0) {
          print k "=" v
        }
      }
    ' "$file" >"$tmp"
  else
    printf '%s=%s\n' "$key" "$value" >"$tmp"
  fi
  mv -f "$tmp" "$file"
}

normalize_endpoint() {
  local raw="$1"
  if [[ -z "$raw" ]]; then
    return 0
  fi
  if [[ "$raw" != http://* && "$raw" != https://* ]]; then
    if [[ "$raw" == *:* ]]; then
      printf 'http://%s\n' "$raw"
    else
      printf 'http://%s:9000\n' "$raw"
    fi
  else
    printf '%s\n' "$raw"
  fi
}

prompt_default() {
  local label="$1" default_val="$2" reply=""
  if (( NON_INTERACTIVE == 1 )); then
    printf '%s\n' "$default_val"
    return 0
  fi
  if [[ -n "$default_val" ]]; then
    read -r -p "${label} [${default_val}] : " reply
  else
    read -r -p "${label} : " reply
  fi
  printf '%s\n' "${reply:-$default_val}"
}

write_mirror_env() {
  local endpoint="$1" provider="$2" region="$3" prefix="$4" ak="$5" sk="$6" cron="$7"
  mkdir -p "$MIRROR_DIR"
  local tmp
  tmp="$(mktemp)"
  {
    printf '# Configuration miroir à chaud — gérée par scripts/setup-mirror.sh\n'
    printf 'MIRROR_ENDPOINT=%s\n' "$endpoint"
    printf 'MIRROR_PROVIDER=%s\n' "$provider"
    printf 'MIRROR_REGION=%s\n' "$region"
    printf 'MIRROR_BUCKET_PREFIX=%s\n' "$prefix"
    printf 'MIRROR_ACCESS_KEY=%s\n' "$ak"
    printf 'MIRROR_SECRET_KEY=%s\n' "$sk"
    printf 'MIRROR_CRON=%s\n' "$cron"
  } >"$tmp"
  chmod 0600 "$tmp"
  mv -f "$tmp" "$MIRROR_ENV"
}

backup_running() {
  [[ -n "$(docker compose ps --status running -q backup 2>/dev/null || true)" ]]
}

ensure_backup_ready() {
  local old_cron="$1" new_cron="$2"
  if ! backup_running; then
    printf 'Démarrage du service backup...\n'
    docker compose up -d backup
  elif [[ "$old_cron" != "$new_cron" ]]; then
    printf 'Mise à jour de la planification cron (%s) : rechargement de backup uniquement...\n' "${new_cron:-aucune}"
    docker compose up -d backup
  fi
}

show_status() {
  printf '=== Configuration miroir active ===\n'
  if [[ -f "$MIRROR_ENV" ]]; then
    printf 'Source : %s (à chaud, sans redémarrage)\n' "$MIRROR_ENV"
    awk -F= '
      /^MIRROR_SECRET_KEY=/ { print "MIRROR_SECRET_KEY=***"; next }
      /^MIRROR_/ { print }
    ' "$MIRROR_ENV"
  else
    printf 'Aucun fichier %s (utilise .env par défaut).\n' "$MIRROR_ENV"
    printf 'MIRROR_ENDPOINT=%s\n' "$(read_env_var "$ROOT_ENV" MIRROR_ENDPOINT)"
  fi

  printf '\n=== Dernier état d'\''exécution ===\n'
  if backup_running; then
    docker compose exec -T backup sh -c \
      'cat /status/last_mirror.status 2>/dev/null || echo "Aucun miroir exécuté."'
  else
    printf 'Le conteneur backup n'\''est pas démarré.\n'
  fi
}

run_mirror_test() {
  (( RUN_TEST == 1 )) || return 0
  if backup_running; then
    printf '\nExécution d'\''un test de réplication miroir...\n'
    docker compose exec -T backup /usr/local/bin/mirror.sh
  else
    printf '\nNote : le conteneur backup n'\''est pas démarré ; lancez `make up` puis `make mirror`.\n'
  fi
}

if [[ -z "$MODE" ]]; then
  if (( NON_INTERACTIVE == 1 )); then
    printf 'Erreur: --mode est requis avec --non-interactive.\n' >&2
    exit 2
  fi
  cat <<'EOF'
=== Assistant miroir MinVault ===
1) Local     — Activer un Site B local sur cette machine (profil Compose site-b)
2) 2ᵉ PC     — Configurer un serveur Site B sur une autre machine (LAN / VPN)
3) Cloud S3  — Configurer Backblaze B2, Wasabi ou autre S3 compatible
4) Désactiver— Couper le miroir immédiatement (à chaud)
5) Statut    — Voir la configuration et le dernier résultat
EOF
  read -r -p "Choix [1-5] : " choice
  case "$choice" in
    1) MODE="local" ;;
    2) MODE="remote" ;;
    3) MODE="cloud" ;;
    4) MODE="disable" ;;
    5) MODE="status" ;;
    *) printf 'Choix invalide.\n' >&2; exit 2 ;;
  esac
fi

OLD_CRON="$(read_env_var "$MIRROR_ENV" MIRROR_CRON)"

case "$MODE" in
  status)
    show_status
    exit 0
    ;;

  disable)
    write_mirror_env "" "Minio" "us-east-1" "$PREFIX" "" "" ""
    printf 'Miroir désactivé à chaud dans %s (aucun redémarrage requis).\n' "$MIRROR_ENV"
    exit 0
    ;;

  local)
    PROVIDER="${PROVIDER:-Minio}"
    REGION="${REGION:-us-east-1}"
    ENDPOINT="http://minio-site-b:9000"
    ACCESS_KEY="${ACCESS_KEY:-$(read_env_var "$MIRROR_ENV" MIRROR_ACCESS_KEY)}"
    ACCESS_KEY="${ACCESS_KEY:-$(read_env_var "$ROOT_ENV" MIRROR_ACCESS_KEY)}"
    ACCESS_KEY="${ACCESS_KEY:-site-b-mirror}"
    SECRET_KEY="${SECRET_KEY:-$(read_env_var "$MIRROR_ENV" MIRROR_SECRET_KEY)}"
    SECRET_KEY="${SECRET_KEY:-$(read_env_var "$ROOT_ENV" MIRROR_SECRET_KEY)}"
    if [[ -z "$SECRET_KEY" ]]; then
      SECRET_KEY="$(gen_secret)"
    fi

    # Synchroniser .env pour que `docker compose --profile site-b` dispose des identifiants
    upsert_env_var "$ROOT_ENV" "MIRROR_ACCESS_KEY" "$ACCESS_KEY"
    upsert_env_var "$ROOT_ENV" "MIRROR_SECRET_KEY" "$SECRET_KEY"

    write_mirror_env "$ENDPOINT" "$PROVIDER" "$REGION" "$PREFIX" "$ACCESS_KEY" "$SECRET_KEY" "$CRON_EXPR"
    printf 'Configuration locale écrite dans %s.\n' "$MIRROR_ENV"

    printf 'Démarrage de minio-site-b (profil site-b)...\n'
    docker compose --profile site-b up -d minio-site-b
    ensure_backup_ready "$OLD_CRON" "$CRON_EXPR"
    run_mirror_test
    ;;

  remote)
    PROVIDER="${PROVIDER:-Minio}"
    REGION="${REGION:-us-east-1}"
    if [[ -z "$ENDPOINT" ]]; then
      ENDPOINT="$(prompt_default "IP ou URL du PC 2 (ex: 192.168.1.50)" "")"
    fi
    ENDPOINT="$(normalize_endpoint "$ENDPOINT")"
    [[ -n "$ENDPOINT" ]] || { printf 'Erreur: --endpoint requis.\n' >&2; exit 2; }

    ACCESS_KEY="${ACCESS_KEY:-$(read_env_var "$MIRROR_ENV" MIRROR_ACCESS_KEY)}"
    ACCESS_KEY="${ACCESS_KEY:-site-b-mirror}"
    SECRET_KEY="${SECRET_KEY:-$(read_env_var "$MIRROR_ENV" MIRROR_SECRET_KEY)}"
    if [[ -z "$SECRET_KEY" ]]; then
      SECRET_KEY="$(gen_secret)"
    fi
    if [[ -z "$CRON_EXPR" ]] && (( NON_INTERACTIVE == 0 )); then
      CRON_EXPR="$(prompt_default "Planification cron (vide = en fin de backup uniquement, ex: */30 * * * *)" "$OLD_CRON")"
    fi

    write_mirror_env "$ENDPOINT" "$PROVIDER" "$REGION" "$PREFIX" "$ACCESS_KEY" "$SECRET_KEY" "$CRON_EXPR"

    # Générer site-b/.env prêt à l'emploi pour le PC 2
    cat >"$SITE_B_ENV" <<EOF
SITE_B_ACCESS_KEY=${ACCESS_KEY}
SITE_B_SECRET_KEY=${SECRET_KEY}
SITE_B_API_PORT=9000
SITE_B_CONSOLE_PORT=9001
EOF
    chmod 0600 "$SITE_B_ENV"
    tar -czf "${ROOT_DIR}/site-b-bundle.tar.gz" -C "$ROOT_DIR" \
      site-b/docker-compose.yml site-b/.env site-b/.env.example site-b/README.md

    printf '\nPC 1 configuré (%s -> %s).\n' "$MIRROR_ENV" "$ENDPOINT"
    printf 'Paquet PC 2 généré : site-b/.env et site-b-bundle.tar.gz\n\n'
    printf 'Sur le PC 2, copiez site-b-bundle.tar.gz puis exécutez :\n'
    printf '  tar xzf site-b-bundle.tar.gz && cd site-b && docker compose up -d\n\n'

    ensure_backup_ready "$OLD_CRON" "$CRON_EXPR"
    if (( NON_INTERACTIVE == 0 )) && (( RUN_TEST == 1 )); then
      read -r -p "Le PC 2 est-il déjà démarré pour tester le miroir maintenant ? [o/N] : " test_now
      if [[ "$test_now" =~ ^[oOyY]$ ]]; then
        run_mirror_test
      fi
    fi
    ;;

  cloud)
    if [[ -z "$PROVIDER" ]]; then
      PROVIDER="$(prompt_default "Provider rclone (Other pour B2, Wasabi, AWS, Minio)" "Other")"
    fi
    if [[ -z "$ENDPOINT" ]]; then
      ENDPOINT="$(prompt_default "Endpoint S3 (ex: https://s3.eu-central-003.backblazeb2.com)" "")"
    fi
    ENDPOINT="$(normalize_endpoint "$ENDPOINT")"
    [[ -n "$ENDPOINT" ]] || { printf 'Erreur: --endpoint requis.\n' >&2; exit 2; }
    if [[ -z "$REGION" ]]; then
      REGION="$(prompt_default "Région S3" "eu-central-003")"
    fi
    if [[ -z "$ACCESS_KEY" ]]; then
      ACCESS_KEY="$(prompt_default "Access Key ID" "")"
    fi
    if [[ -z "$SECRET_KEY" ]]; then
      if (( NON_INTERACTIVE == 1 )); then
        printf 'Erreur: --secret-key requis en mode non-interactif.\n' >&2
        exit 2
      fi
      read -r -s -p "Secret Access Key : " SECRET_KEY
      printf '\n'
    fi
    [[ -n "$ACCESS_KEY" && -n "$SECRET_KEY" ]] || {
      printf 'Erreur: identifiants incomplets.\n' >&2
      exit 2
    }
    if [[ -z "$CRON_EXPR" ]] && (( NON_INTERACTIVE == 0 )); then
      CRON_EXPR="$(prompt_default "Planification cron (vide = en fin de backup uniquement)" "$OLD_CRON")"
    fi

    write_mirror_env "$ENDPOINT" "$PROVIDER" "$REGION" "$PREFIX" "$ACCESS_KEY" "$SECRET_KEY" "$CRON_EXPR"
    printf 'Configuration cloud écrite dans %s.\n' "$MIRROR_ENV"
    ensure_backup_ready "$OLD_CRON" "$CRON_EXPR"
    run_mirror_test
    ;;

  *)
    printf 'Mode inconnu: %s\n' "$MODE" >&2
    usage >&2
    exit 2
    ;;
esac
