"""Client découplé vers le module ``melodi_branches`` via ``hook_manager.action``.

Responsabilité unique :
    Encapsuler tous les appels de lecture vers ``melodi_branches`` (liste des
    agences actives, détail d'une agence, résolution de noms par lot) sans
    aucun import direct de ``modules.melodi_branches.*`` (Règle 2).
"""

from __future__ import annotations

import logging
from typing import Any

from core.application import Application

logger = logging.getLogger("melodi_wallet.branch_client")


def _resolve_app(app: Any = None) -> Any | None:
    """Résout l'instance ``Application`` active."""
    if app is not None:
        return app
    return Application.get_instance()


async def _execute_branches_action(
    action_name: str,
    payload: dict[str, Any] | None = None,
    *,
    app: Any = None,
) -> Any:
    """Exécute une action déclarée par ``melodi_branches`` si disponible."""
    target_app = _resolve_app(app)
    hook_manager = getattr(target_app, "hook_manager", None) if target_app is not None else None
    if hook_manager is None or not hasattr(hook_manager, "action"):
        return None
    try:
        return await hook_manager.action.execute("melodi_branches", action_name, payload or {})
    except Exception as exc:
        logger.debug("Action melodi_branches.%s indisponible: %s", action_name, exc)
        return None


async def get_branch(branch_id: str, *, app: Any = None) -> dict[str, Any] | None:
    """Retourne le dictionnaire d'une agence via ``melodi_branches.branches.get``."""
    if not branch_id:
        return None
    res = await _execute_branches_action("branches.get", {"branch_id": str(branch_id)}, app=app)
    return res if isinstance(res, dict) else None


async def list_active_branches(*, app: Any = None) -> list[dict[str, Any]]:
    """Liste les agences actives via ``melodi_branches.branches.list``."""
    res = await _execute_branches_action("branches.list", {"active_only": True}, app=app)
    if isinstance(res, dict):
        items = res.get("items") or res.get("branches") or []
        return list(items) if isinstance(items, list) else []
    if isinstance(res, list):
        return res
    return []


async def resolve_branch_names(branch_ids: list[str] | set[str], *, app: Any = None) -> dict[str, str]:
    """Résout en lot une table ``{branch_id: name}`` via ``melodi_branches.branches.resolve``."""
    ids = [str(bid) for bid in branch_ids if bid]
    if not ids:
        return {}
    res = await _execute_branches_action("branches.resolve", {"branch_ids": ids}, app=app)
    if not isinstance(res, dict):
        return {}
    mapping: dict[str, str] = {}
    for bid, info in res.items():
        if isinstance(info, dict):
            mapping[str(bid)] = str(info.get("name") or "")
        elif isinstance(info, str):
            mapping[str(bid)] = info
    return mapping
