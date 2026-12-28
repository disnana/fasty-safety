from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum

from fastapi import Depends, HTTPException

from .design import PolicyValue

_RoleResolver = Callable[..., PolicyValue | None | Awaitable[PolicyValue | None]]
_IdentityResolver = Callable[..., int | str | None | Awaitable[int | str | None]]


@dataclass(frozen=True)
class _RoleRequirement:
    role: PolicyValue
    current_role: _RoleResolver


@dataclass(frozen=True)
class _OwnerRequirement:
    actor_id: _IdentityResolver
    owner_id: _IdentityResolver


def require_role(role: PolicyValue, *, current_role: _RoleResolver) -> Callable[..., None]:
    """Create a FastAPI check for one role obtained from a trusted dependency."""
    if not isinstance(role, Enum) and (type(role) is not str or not role.strip()):
        raise ValueError("A required role must be a nonempty string or an Enum member")
    if not callable(current_role):
        raise TypeError("current_role must be a callable FastAPI dependency")

    def check_role(actual: PolicyValue | None = Depends(current_role)) -> None:
        if isinstance(role, Enum):
            allowed = actual is role
        else:
            allowed = type(actual) is str and actual == role
        if not allowed:
            raise HTTPException(status_code=403, detail="Forbidden")

    setattr(check_role, "_fasty_safety_role", _RoleRequirement(role, current_role))
    return check_role


def _role_requirement(dependency: object) -> _RoleRequirement | None:
    requirement = getattr(dependency, "_fasty_safety_role", None)
    return requirement if isinstance(requirement, _RoleRequirement) else None


def require_owner(
    *,
    actor_id: _IdentityResolver,
    owner_id: _IdentityResolver,
    on_denied: Callable[[], HTTPException] | None = None,
) -> Callable[..., None]:
    """Check that an authenticated actor matches the owner of the requested resource."""
    if not callable(actor_id) or not callable(owner_id):
        raise TypeError("actor_id and owner_id must be callable FastAPI dependencies")
    if actor_id is owner_id:
        raise ValueError("actor_id and owner_id must be separate dependencies")
    if on_denied is not None and not callable(on_denied):
        raise TypeError("on_denied must be a callable exception factory")

    def check_owner(
        actor: int | str | None = Depends(actor_id),
        owner: int | str | None = Depends(owner_id),
    ) -> None:
        if ((type(actor) is int or (type(actor) is str and bool(actor.strip())))
                and type(actor) is type(owner) and actor == owner):
            return
        if on_denied is not None:
            raise on_denied()
        raise HTTPException(status_code=403, detail="Forbidden")

    setattr(check_owner, "_fasty_safety_owner", _OwnerRequirement(actor_id, owner_id))
    return check_owner


def _owner_requirement(dependency: object) -> _OwnerRequirement | None:
    requirement = getattr(dependency, "_fasty_safety_owner", None)
    return requirement if isinstance(requirement, _OwnerRequirement) else None
