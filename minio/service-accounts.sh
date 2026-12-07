#!/usr/bin/env bash
# shellcheck disable=SC2034
ACCOUNT_NAMES="app-docs app-media app-logs auditeur backup-agent app-portal"

ACCOUNT_app_docs_SECRET_VAR="APP_DOCS_SECRET"
ACCOUNT_app_docs_POLICIES="rw-documents"
ACCOUNT_app_docs_GROUP=""

ACCOUNT_app_media_SECRET_VAR="APP_MEDIA_SECRET"
ACCOUNT_app_media_POLICIES="rw-media"
ACCOUNT_app_media_GROUP=""

ACCOUNT_app_logs_SECRET_VAR="APP_LOGS_SECRET"
ACCOUNT_app_logs_POLICIES="write-logs"
ACCOUNT_app_logs_GROUP=""

ACCOUNT_auditeur_SECRET_VAR="AUDITOR_SECRET"
ACCOUNT_auditeur_POLICIES="readonly-all"
ACCOUNT_auditeur_GROUP="auditors"

ACCOUNT_backup_agent_SECRET_VAR="BACKUP_AGENT_SECRET"
ACCOUNT_backup_agent_POLICIES="backup-readonly backup-immutable-write"
ACCOUNT_backup_agent_GROUP=""

ACCOUNT_app_portal_SECRET_VAR="APP_PORTAL_SECRET"
ACCOUNT_app_portal_POLICIES="rw-portal"
ACCOUNT_app_portal_GROUP=""

GROUP_auditors_POLICIES="readonly-all"
