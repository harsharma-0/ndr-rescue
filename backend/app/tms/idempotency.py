import hashlib
import json
from typing import Any


def idempotency_key(ndr_id: str, action: str, payload: dict[str, Any], revision: int = 0) -> str:
    """Return the same key for the same decision, even after a restart.

    `revision` counts the decisions made for this NDR. Without it, a customer who
    goes morning -> evening -> morning would reuse the first key, and the TMS would
    ignore the last change as a duplicate.
    """
    body = json.dumps([ndr_id, action, payload, revision], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(body.encode()).hexdigest()
