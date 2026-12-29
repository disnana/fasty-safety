from collections.abc import Awaitable, Callable, Sequence, Set
from dataclasses import dataclass
from enum import Enum
from typing import cast

from fastapi import Depends, HTTPException, Request

from ._evidence import EvidenceCondition, _record_guard_denial

from .design import PolicyValue

# FastAPI injects Request by its concrete annotation. The default keeps direct guard calls usable.
_NO_REQUEST = cast(Request, None)

_RoleResolver = Callable[..., PolicyValue | None | Awaitable[PolicyValue | None]]
_Permissions = Sequence[PolicyValue] | Set[PolicyValue]
_PermissionResolver = Callable[..., _Permissions | None | Awaitable[_Permissions | None]]
_IdentityResolver = Callable[..., int | str | None | Awaitable[int | str | None]]


@dataclass(frozen=True)
class _RoleRequirement:
    role: PolicyValue
    current_role: _RoleResolver


@dataclass(frozen=True)
class _PermissionRequirement:
    permission: PolicyValue
    current_permissions: _PermissionResolver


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

    def check_role(
        actual: PolicyValue | None = Depends(current_role), *, request: Request = _NO_REQUEST,
    ) -> None:
        if isinstance(role, Enum):
            allowed = actual is role
        else:
            allowed = type(actual) is str and actual == role
        if not allowed:
            _record_guard_denial(request, check_role, "different_role", 403)
            raise HTTPException(status_code=403, detail="Forbidden")

    setattr(check_role, "_fasty_safety_role", _RoleRequirement(role, current_role))
    return check_role


def _role_requirement(dependency: object) -> _RoleRequirement | None:
    requirement = getattr(dependency, "_fasty_safety_role", None)
    return requirement if isinstance(requirement, _RoleRequirement) else None


def require_permission(
    permission: PolicyValue, *, current_permissions: _PermissionResolver,
) -> Callable[..., None]:
    """Require one exact permission from a trusted FastAPI dependency."""
    if not isinstance(permission, Enum) and (type(permission) is not str or not permission.strip()):
        raise ValueError("A required permission must be a nonempty string or an Enum member")
    if not callable(current_permissions):
        raise TypeError("current_permissions must be a callable FastAPI dependency")

    def check_permission(
        actual: _Permissions | None = Depends(current_permissions), *, request: Request = _NO_REQUEST,
    ) -> None:
        if isinstance(actual, (Sequence, Set)) and not isinstance(actual, (str, bytes, bytearray)):
            if isinstance(permission, Enum):
                allowed = any(value is permission for value in actual)
            else:
                allowed = any(type(value) is str and value == permission for value in actual)
            if allowed:
                return
        _record_guard_denial(request, check_permission, "missing_permission", 403)
        raise HTTPException(status_code=403, detail="Forbidden")

    setattr(check_permission, "_fasty_safety_permission", _PermissionRequirement(permission, current_permissions))
    return check_permission


def _permission_requirement(dependency: object) -> _PermissionRequirement | None:
    requirement = getattr(dependency, "_fasty_safety_permission", None)
    return requirement if isinstance(requirement, _PermissionRequirement) else None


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
        *,
        request: Request = _NO_REQUEST,
    ) -> None:
        if ((type(actor) is int or (type(actor) is str and bool(actor.strip())))
                and type(actor) is type(owner) and actor == owner):
            return
        error = on_denied() if on_denied is not None else HTTPException(status_code=403, detail="Forbidden")
        condition: EvidenceCondition = (
            "missing_actor" if actor is None else "missing_owner" if owner is None else "different_owner"
        )
        _record_guard_denial(request, check_owner, condition, error.status_code)
        raise error

    setattr(check_owner, "_fasty_safety_owner", _OwnerRequirement(actor_id, owner_id))
    return check_owner


def _owner_requirement(dependency: object) -> _OwnerRequirement | None:
    requirement = getattr(dependency, "_fasty_safety_owner", None)
    return requirement if isinstance(requirement, _OwnerRequirement) else None
