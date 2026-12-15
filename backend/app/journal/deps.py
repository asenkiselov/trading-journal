"""What every journal route needs: a database session and the signed-in owner."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.journal.store import owned
from app.models import User


def database(request: Request):
    with Session(request.app.state.engine) as db:
        yield db


def signed_in(request: Request) -> User:
    return request.state.user


def actor(request: Request) -> str:
    """Who writes: the agent's name for a key (D8ba-3), else the signed-in user's."""
    agent = getattr(request.state, "agent", None)
    return agent.author if agent else request.state.user.username


Db = Annotated[Session, Depends(database)]
Actor = Annotated[str, Depends(actor)]
Owner = Annotated[User, Depends(signed_in)]


def fetch(db, model, owner_id, row_id):
    """One row of this owner; another owner's id looks the same as a missing one."""
    row = db.scalar(owned(model, owner_id).where(model.id == row_id))
    if not row:
        raise HTTPException(404, "Not found.")
    return row
