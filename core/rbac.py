"""Roles, permissions and row scope. Every service imports this one matrix."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Role(StrEnum):
    ADMIN = "administrator"
    LEADERSHIP = "leadership"
    SALES_MANAGER = "sales_manager"
    ANALYST = "analyst"


class Perm(StrEnum):
    EXECUTIVE = "dashboard:executive"
    SALES = "analytics:sales"
    ACCOUNTS = "analytics:accounts"
    PRODUCTS = "analytics:products"
    MARGIN = "data:margin"
    AI_SALES = "ai:sales"
    AI_REPORTING = "ai:reporting"
    AI_PRICING = "ai:pricing"
    UPLOAD = "data:upload"
    PIPELINE_VIEW = "pipeline:view"
    ADMIN = "admin:manage"


PERMISSIONS: dict[Role, frozenset[Perm]] = {
    Role.ADMIN: frozenset(Perm),
    Role.LEADERSHIP: frozenset({Perm.EXECUTIVE, Perm.SALES, Perm.ACCOUNTS, Perm.PRODUCTS, Perm.MARGIN, Perm.AI_SALES, Perm.AI_REPORTING, Perm.AI_PRICING}),
    Role.SALES_MANAGER: frozenset({Perm.SALES, Perm.ACCOUNTS, Perm.PRODUCTS, Perm.AI_SALES}),
    Role.ANALYST: frozenset({Perm.SALES, Perm.PRODUCTS, Perm.AI_SALES, Perm.AI_PRICING, Perm.UPLOAD, Perm.PIPELINE_VIEW}),
}


class Forbidden(PermissionError):
    """The caller is known but not allowed to do this."""


@dataclass(frozen=True)
class Principal:
    email: str
    role: Role
    name: str = ""
    markets: tuple[str, ...] | None = None  # None = every market

    @property
    def permissions(self) -> frozenset[Perm]:
        return PERMISSIONS[self.role]

    def can(self, perm: Perm) -> bool:
        return perm in self.permissions

    def require(self, perm: Perm) -> None:
        if not self.can(perm):
            raise Forbidden(f"role '{self.role}' lacks permission '{perm}'")

    def scope(self, requested: list[str] | None = None) -> list[str] | None:
        """Markets a query may touch. Asking for a market outside the scope is an error, not a silent omission."""
        if not requested:
            return list(self.markets) if self.markets is not None else None
        wanted = [m.upper() for m in requested]
        if self.markets is not None and (outside := sorted(set(wanted) - set(self.markets))):
            raise Forbidden(f"no access to market(s): {', '.join(outside)}")
        return wanted
