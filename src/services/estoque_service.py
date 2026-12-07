from __future__ import annotations

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session

from src.auth.permissions import require_write
from src.models.base import OrigemModulo, TipoMovimentacaoEstoque, utcnow
from src.models.estoque import MovimentacaoEstoque
from src.models.usuarios import Usuario
from src.repositories.cadastro_repo import CadastroRepository
from src.repositories.estoque_repo import EstoqueRepository
from src.services.exceptions import (
    EntidadeNaoEncontradaError,
    EstoqueInsuficienteError,
    RegraNegocioError,
)


class EstoqueService:
    """Serviço central de controle de estoque: toda alteração de saldo passa obrigatoriamente por aqui."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.cadastro_repo = CadastroRepository(session)
        self.estoque_repo = EstoqueRepository(session)

    def registrar_entrada(
        self,
        actor: Usuario,
        *,
        produto_id: int,
        quantidade: int,
        tipo: TipoMovimentacaoEstoque,
        origem_modulo: OrigemModulo,
        origem_id: int | None = None,
        custo_unitario: Decimal | None = None,
        recalcular_custo_medio: bool = False,
        motivo: str | None = None,
        data_movimentacao: datetime | None = None,
    ) -> MovimentacaoEstoque:
        require_write(actor)
        if quantidade <= 0:
            raise RegraNegocioError("Quantidade de entrada deve ser maior que zero.")

        produto = self.cadastro_repo.get_produto(produto_id)
        if produto is None:
            raise EntidadeNaoEncontradaError(f"Produto {produto_id} não encontrado.")

        saldo_anterior = produto.estoque_atual
        saldo_posterior = saldo_anterior + quantidade
        custo_ref = (
            Decimal(custo_unitario)
            if custo_unitario is not None
            else Decimal(produto.preco_custo)
        )

        if recalcular_custo_medio and custo_ref >= 0 and saldo_posterior > 0:
            valor_atual = Decimal(saldo_anterior) * Decimal(produto.preco_custo)
            valor_entrada = Decimal(quantidade) * custo_ref
            novo_custo = ((valor_atual + valor_entrada) / Decimal(saldo_posterior)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            produto.preco_custo = novo_custo

        produto.estoque_atual = saldo_posterior

        mov = MovimentacaoEstoque(
            produto_id=produto.id,
            tipo=tipo.value,
            quantidade=quantidade,
            saldo_anterior=saldo_anterior,
            saldo_posterior=saldo_posterior,
            custo_unitario=custo_ref,
            origem_modulo=origem_modulo.value,
            origem_id=origem_id,
            motivo=motivo,
            usuario_id=actor.id,
            criado_em=data_movimentacao or utcnow(),
        )
        return self.estoque_repo.add_movimentacao(mov)

    def registrar_saida(
        self,
        actor: Usuario,
        *,
        produto_id: int,
        quantidade: int,
        tipo: TipoMovimentacaoEstoque,
        origem_modulo: OrigemModulo,
        origem_id: int | None = None,
        motivo: str | None = None,
        data_movimentacao: datetime | None = None,
    ) -> MovimentacaoEstoque:
        require_write(actor)
        if quantidade <= 0:
            raise RegraNegocioError("Quantidade de saída deve ser maior que zero.")

        produto = self.cadastro_repo.get_produto(produto_id)
        if produto is None:
            raise EntidadeNaoEncontradaError(f"Produto {produto_id} não encontrado.")

        if produto.estoque_atual < quantidade:
            raise EstoqueInsuficienteError(
                f"Estoque insuficiente para '{produto.nome}' (SKU {produto.sku}): "
                f"disponível={produto.estoque_atual}, solicitado={quantidade}."
            )

        saldo_anterior = produto.estoque_atual
        saldo_posterior = saldo_anterior - quantidade
        produto.estoque_atual = saldo_posterior

        mov = MovimentacaoEstoque(
            produto_id=produto.id,
            tipo=tipo.value,
            quantidade=quantidade,
            saldo_anterior=saldo_anterior,
            saldo_posterior=saldo_posterior,
            custo_unitario=Decimal(produto.preco_custo),
            origem_modulo=origem_modulo.value,
            origem_id=origem_id,
            motivo=motivo,
            usuario_id=actor.id,
            criado_em=data_movimentacao or utcnow(),
        )
        return self.estoque_repo.add_movimentacao(mov)

    def ajustar_inventario(
        self,
        actor: Usuario,
        *,
        produto_id: int,
        nova_quantidade: int,
        motivo: str,
        data_movimentacao: datetime | None = None,
    ) -> MovimentacaoEstoque | None:
        require_write(actor)
        if nova_quantidade < 0:
            raise RegraNegocioError("Quantidade de inventário não pode ser negativa.")
        if not motivo or not motivo.strip():
            raise RegraNegocioError("Motivo do ajuste de inventário é obrigatório.")

        produto = self.cadastro_repo.get_produto(produto_id)
        if produto is None:
            raise EntidadeNaoEncontradaError("Produto não encontrado.")

        delta = nova_quantidade - produto.estoque_atual
        if delta == 0:
            return None
        if delta > 0:
            return self.registrar_entrada(
                actor,
                produto_id=produto_id,
                quantidade=delta,
                tipo=TipoMovimentacaoEstoque.AJUSTE_ENTRADA,
                origem_modulo=OrigemModulo.ESTOQUE,
                motivo=motivo.strip(),
                data_movimentacao=data_movimentacao,
            )
        return self.registrar_saida(
            actor,
            produto_id=produto_id,
            quantidade=abs(delta),
            tipo=TipoMovimentacaoEstoque.AJUSTE_SAIDA,
            origem_modulo=OrigemModulo.ESTOQUE,
            motivo=motivo.strip(),
            data_movimentacao=data_movimentacao,
        )
