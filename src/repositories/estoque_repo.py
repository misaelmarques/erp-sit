from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from src.models.estoque import MovimentacaoEstoque


class EstoqueRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add_movimentacao(self, mov: MovimentacaoEstoque) -> MovimentacaoEstoque:
        self.session.add(mov)
        self.session.flush()
        return mov

    def list_movimentacoes(
        self,
        *,
        produto_id: int | None = None,
        tipo: str | None = None,
        origem_modulo: str | None = None,
        data_inicio: datetime | None = None,
        data_fim: datetime | None = None,
        limit: int = 200,
    ) -> list[MovimentacaoEstoque]:
        stmt = (
            select(MovimentacaoEstoque)
            .options(
                joinedload(MovimentacaoEstoque.produto),
                joinedload(MovimentacaoEstoque.usuario),
            )
            .order_by(MovimentacaoEstoque.criado_em.desc(), MovimentacaoEstoque.id.desc())
            .limit(limit)
        )
        if produto_id is not None:
            stmt = stmt.where(MovimentacaoEstoque.produto_id == produto_id)
        if tipo:
            stmt = stmt.where(MovimentacaoEstoque.tipo == tipo)
        if origem_modulo:
            stmt = stmt.where(MovimentacaoEstoque.origem_modulo == origem_modulo)
        if data_inicio is not None:
            stmt = stmt.where(MovimentacaoEstoque.criado_em >= data_inicio)
        if data_fim is not None:
            stmt = stmt.where(MovimentacaoEstoque.criado_em <= data_fim)
        return list(self.session.scalars(stmt).all())
