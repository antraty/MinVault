"""Registre Prometheus dédié au portail (cardinalité bornée)."""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest


class PortalMetrics:
    """Métriques du portail, isolées du registre global de prometheus_client."""

    def __init__(self) -> None:
        self.registry = CollectorRegistry(auto_describe=True)
        self.requests = Counter(
            "minvault_portal_requests_total",
            "Requêtes HTTP traitées par le portail.",
            labelnames=("method", "route", "status"),
            registry=self.registry,
        )
        self.duration = Histogram(
            "minvault_portal_request_duration_seconds",
            "Durée des requêtes HTTP du portail.",
            labelnames=("route",),
            registry=self.registry,
        )
        self.upload_bytes = Counter(
            "minvault_portal_upload_bytes_total",
            "Octets acceptés par l'endpoint d'envoi du portail.",
            registry=self.registry,
        )
        self.s3_errors = Counter(
            "minvault_portal_s3_errors_total",
            "Erreurs S3 observées par le portail.",
            labelnames=("operation",),
            registry=self.registry,
        )

    def render(self) -> bytes:
        return generate_latest(self.registry)
