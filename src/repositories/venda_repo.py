from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from src.models.base import StatusVenda
from src.models.vendas import Venda, VendaItem


class VendaRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_venda(self, venda_id: int) -> Venda | None:
        stmt = (
            select(Venda)
            .options(
                joinedload(Venda.cliente),
                joinedload(Venda.ordem_servico),
                joinedload(Venda.usuario),
                joinedload(Venda.itens).joinedload(VendaItem.produto),
                joinedload(Venda.itens).joinedload(VendaItem.servico),
            )
            .where(Venda.id == venda_id)
        )
        return self.session.scalar(stmt)

    def get_venda_by_os(self, os_id: int) -> Venda | None:
        return self.session.scalar(
            select(Venda).where(
                Venda.os_id == os_id,
                Venda.status != StatusVenda.CANCELADA.value,
            )
        )

    def list_vendas(
        self,
        *,
        status: str | None = None,
        tipo: str | None = None,
        cliente_id: int | None = None,
        limit: int = 200,
    ) -> list[Venda]:
        stmt = (
            select(Venda)
            .options(
                joinedload(Venda.cliente),
                joinedload(Venda.ordem_servico),
                joinedload(Venda.usuario),
                joinedload(Venda.itens),
            )
            .order_by(Venda.criado_em.desc(), Venda.id.desc())
            .limit(limit)
        )
        if status:
            stmt = stmt.where(Venda.status == status)
        if tipo:
            stmt = stmt.where(Venda.tipo == tipo)
        if cliente_id is not None:
            stmt = stmt.where(Venda.cliente_id == cliente_id)
        return list(self.session.scalars(stmt).unique().all())

    def proximo_numero(self, ano: int | None = None) -> str:
        year = ano or date.today().year
        prefix = f"VND-{year}-"
        total = self.session.scalar(
            select(func.count(Venda.id)).where(Venda.numero.like(f"{prefix}%"))
        )
        seq = int(total or 0) + 1
        while self.session.scalar(select(Venda.id).where(Venda.numero == f"{prefix}{seq:04d}")):
            seq += 1
        return f"{prefix}{seq:04d}"

    def add(self, venda: Venda) -> Venda:
        self.session.add(venda)
        self.session.flush()
        return venda
