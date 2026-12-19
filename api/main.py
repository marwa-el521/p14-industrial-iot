from datetime import datetime, timezone
from typing import Optional, Tuple
import redis
from fastapi import FastAPI, HTTPException, Depends, Query

from common.config import (
    MACHINE_IDS,
    MACHINES_ALERT_SET,
    STATS_HASH,
)
from common.interfaces import StateStore, HistoryStore
from ingestion.consumer import get_redis_client, build_stores

app = FastAPI(
    title="P14 Industrial IoT API",
    description="API de supervision industrielle temps réel (Redis) et historique (Cassandra)",
    version="1.0.0",
)


def get_dependencies() -> Tuple[redis.Redis, StateStore, HistoryStore]:
    """Fournit la connexion Redis ainsi que les stores d'état et d'historique."""
    client = get_redis_client()
    state_store, history_store = build_stores(client)
    return client, state_store, history_store


def _validate_machine_id(machine_id: str) -> str:
    """Normalise et vérifie que machine_id fait partie de M01..M20, sinon lève 404."""
    normalized = machine_id.strip().upper()
    if normalized not in MACHINE_IDS:
        raise HTTPException(
            status_code=404,
            detail=f"Machine '{machine_id}' inconnue (attendu: M01 à M20).",
        )
    return normalized


@app.get("/health", tags=["Système"])
def health_check(deps: Tuple = Depends(get_dependencies)):
    """Route 1 : Vérifie que l'API et Redis sont opérationnels (sinon 503)."""
    client, _, _ = deps
    try:
        client.ping()
        return {
            "status": "ok",
            "redis": "connected",
            # Stockage utilisé ; sa disponibilité n'est pas testée par cette route
            "history_backend": "cassandra",
        }
    except redis.RedisError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Service Redis indisponible: {exc}",
        )


@app.get("/machines", tags=["Machines"])
def list_machines(deps: Tuple = Depends(get_dependencies)):
    """Route 2 : Retourne l'état actuel de toutes les machines actives."""
    _, state_store, _ = deps
    try:
        states = state_store.get_all_states()
        return {"count": len(states), "machines": states}
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail=f"Redis indisponible: {exc}")


@app.get("/machines/{machine_id}", tags=["Machines"])
def get_machine(machine_id: str, deps: Tuple = Depends(get_dependencies)):
    """Route 3 : Retourne l'état actuel d'une machine précise (404 si introuvable)."""
    normalized_id = _validate_machine_id(machine_id)
    _, state_store, _ = deps
    try:
        state = state_store.get_state(normalized_id)
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail=f"Redis indisponible: {exc}")

    if not state:
        raise HTTPException(
            status_code=404,
            detail=f"Aucune donnée disponible pour la machine '{normalized_id}'.",
        )
    return state


@app.get("/history/{machine_id}", tags=["Historique"])
def get_machine_history(
    machine_id: str,
    day: Optional[str] = Query(default=None, description="Jour au format YYYY-MM-DD (défaut: aujourd'hui UTC)"),
    start: Optional[str] = Query(default=None, description="Début ISO 8601 UTC"),
    end: Optional[str] = Query(default=None, description="Fin ISO 8601 UTC"),
    limit: int = Query(default=100, ge=1, le=5000, description="Nombre max de mesures"),
    deps: Tuple = Depends(get_dependencies),
):
    """Route 4 : Retourne l'historique d'une machine pour un jour donné."""
    normalized_id = _validate_machine_id(machine_id)
    target_day = day or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    _, _, history_store = deps

    try:
        records = history_store.get_history(
            machine_id=normalized_id,
            day=target_day,
            start=start,
            end=end,
            limit=limit,
        )
        return {
            "machine_id": normalized_id,
            "day": target_day,
            "count": len(records),
            "measurements": records,
        }
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Stockage historique indisponible: {exc}",
        )


@app.get("/alerts", tags=["Alertes"])
def get_alerts(
    day: Optional[str] = Query(default=None, description="Filtrer par jour YYYY-MM-DD (sinon alertes récentes Redis)"),
    limit: int = Query(default=20, ge=1, le=500, description="Nombre max d'alertes récentes"),
    deps: Tuple = Depends(get_dependencies),
):
    """Route 5 : Retourne les alertes récentes (ou par jour) et les machines en alerte."""
    client, state_store, history_store = deps
    try:
        active_machines = sorted(list(client.smembers(MACHINES_ALERT_SET)))
        if day:
            alerts = history_store.get_alerts(day)
        else:
            alerts = state_store.recent_alerts(n=limit)

        return {
            "active_machines": active_machines,
            "count": len(alerts),
            "alerts": alerts,
        }
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Impossible de récupérer les alertes: {exc}",
        )


@app.get("/stats", tags=["Statistiques"])
def get_stats(deps: Tuple = Depends(get_dependencies)):
    """Route 6 : Retourne les compteurs globaux (processed, rejected, alerts)."""
    client, _, _ = deps
    try:
        raw_stats = client.hgetall(STATS_HASH)
        active_alerts_count = client.scard(MACHINES_ALERT_SET)
        return {
            "processed": int(raw_stats.get("processed", 0)),
            "rejected": int(raw_stats.get("rejected", 0)),
            "alerts": int(raw_stats.get("alerts", 0)),
            "machines_in_alert": int(active_alerts_count),
        }
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail=f"Redis indisponible: {exc}")
