"""Gate-camera counting: lot configuration (hosts) and crossing events (cv-edge-service)."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import AwareDatetime, BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.routes.lots import require_internal_key
from services.public_lots_service.services import gate_counter
from services.public_lots_service.services.gate_counter import CountState
from services.shared.auth import require_role
from services.shared.database import get_session
from services.shared.models import GateEventType, LotStatus, User

router = APIRouter(prefix="/v1/lots", tags=["gate-camera"])

MAX_CAPACITY = 10_000
require_host = require_role("host")


class GateConfigIn(BaseModel):
    """Request to configure gate counting for a lot: whether camera counting is on, the capacity,
    and the starting number of cars. The cars cannot exceed the capacity.
    """

    cv_enabled: bool = True
    capacity: int = Field(ge=1, le=MAX_CAPACITY)
    occupied: int = Field(default=0, ge=0, le=MAX_CAPACITY)

    @model_validator(mode="after")
    def _fits(self) -> "GateConfigIn":
        """Reject a configuration whose occupied count is larger than the capacity."""
        if self.occupied > self.capacity:
            raise ValueError("occupied cannot exceed capacity")
        return self


class GateEventIn(BaseModel):
    """One car crossing the gate: a unique event id (a retry with the same id is ignored), the
    operator, whether it entered or exited, the time, and the detection confidence.
    """

    # Chosen by the sender; a retry with the same id is a no-op.
    event_id: uuid.UUID
    operator_id: uuid.UUID
    type: Literal["entered", "exited"]
    timestamp: AwareDatetime
    confidence: float = Field(ge=0, le=1)


class CountOut(BaseModel):
    """Current gate count of a lot: capacity, occupied, free spots, the status derived from them,
    and whether the last event was applied.
    """

    lot_id: str
    capacity: int
    occupied: int
    free_spots: int
    status: LotStatus
    applied: bool = True


def _out(state: CountState) -> CountOut:
    """Convert the internal count state to the API response."""
    return CountOut(
        lot_id=state.lot_id,
        capacity=state.capacity,
        occupied=state.occupied,
        free_spots=state.free_spots,
        status=state.status,
        applied=state.applied,
    )


@router.put("/{lot_id}/gate", response_model=CountOut)
async def configure_gate(
    lot_id: str,
    body: GateConfigIn,
    _host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> CountOut:
    """Enable camera counting for a lot and set its capacity and the cars inside right now."""
    state = await gate_counter.configure(
        session,
        lot_id,
        operator_id=_host.id,
        enabled=body.cv_enabled,
        capacity=body.capacity,
        occupied=body.occupied,
    )
    return _out(state)


@router.get("/{lot_id}/gate/access", status_code=204)
async def verify_gate_access(
    lot_id: str,
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Allow the CV service to verify the signed-in user's lot-specific permission."""
    await gate_counter.require_gate_operator(session, lot_id, host.id)
    return Response(status_code=204)


@router.post(
    "/{lot_id}/events", response_model=CountOut, dependencies=[Depends(require_internal_key)]
)
async def post_event(
    lot_id: str, body: GateEventIn, session: AsyncSession = Depends(get_session)
) -> CountOut:
    """A car crossed the lot's gate line: entered -> one spot fewer, exited -> one more."""
    state = await gate_counter.apply_event(
        session,
        lot_id,
        event_id=body.event_id,
        operator_id=body.operator_id,
        type=GateEventType(body.type),
        occurred_at=body.timestamp,
        confidence=body.confidence,
    )
    return _out(state)
