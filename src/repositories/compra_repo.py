from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from src.models.compras import Compra, CompraItem


class CompraRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_compra(self, compra_id: int) -> Compra | None:
        stmt = (
            select(Compra)
            .options(
                joinedload(Compra.fornecedor),
                joinedload(Compra.usuario),
                joinedload(Compra.itens).joinedload(CompraItem.produto),
            )
            .where(Compra.id == compra_id)
        )
        return self.session.scalar(stmt)

    def list_compras(
        self, *, status: str | None = None, fornecedor_id: int | None = None, limit: int = 200
    ) -> list[Compra]:
        stmt = (
            select(Compra)
            .options(
                joinedload(Compra.fornecedor),
                joinedload(Compra.usuario),
                joinedload(Compra.itens),
            )
            .order_by(Compra.data_compra.desc(), Compra.id.desc())
            .limit(limit)
        )
        if status:
            stmt = stmt.where(Compra.status == status)
        if fornecedor_id is not None:
            stmt = stmt.where(Compra.fornecedor_id == fornecedor_id)
        return list(self.session.scalars(stmt).unique().all())

    def proximo_numero(self, ano: int | None = None) -> str:
        year = ano or date.today().year
        prefix = f"CMP-{year}-"
        total = self.session.scalar(
            select(func.count(Compra.id)).where(Compra.numero.like(f"{prefix}%"))
        )
        seq = int(total or 0) + 1
        while self.session.scalar(select(Compra.id).where(Compra.numero == f"{prefix}{seq:04d}")):
            seq += 1
        return f"{prefix}{seq:04d}"

    def add(self, compra: Compra) -> Compra:
        self.session.add(compra)
        self.session.flush()
        return compra
