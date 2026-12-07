from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session

from src.auth.permissions import require_admin, require_write
from src.models.base import (
    FormaPagamento,
    OrigemModulo,
    StatusCompra,
    TipoMovimentacaoEstoque,
    TipoTituloFinanceiro,
    utcnow,
)
from src.models.compras import Compra, CompraItem
from src.models.usuarios import Usuario
from src.repositories.cadastro_repo import CadastroRepository
from src.repositories.compra_repo import CompraRepository
from src.services.estoque_service import EstoqueService
from src.services.exceptions import EntidadeNaoEncontradaError, RegraNegocioError
from src.services.financeiro_service import FinanceiroService


class CompraService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = CompraRepository(session)
        self.cadastro_repo = CadastroRepository(session)
        self.estoque_service = EstoqueService(session)
        self.financeiro_service = FinanceiroService(session)

    def criar_compra(
        self,
        actor: Usuario,
        *,
        fornecedor_id: int,
        itens: list[dict],
        forma_pagamento: str = FormaPagamento.BOLETO.value,
        parcelas: int = 1,
        data_compra: date | None = None,
        observacoes: str | None = None,
        receber_agora: bool = False,
        primeiro_vencimento: date | None = None,
        data_recebimento: datetime | None = None,
    ) -> Compra:
        require_write(actor)
        fornecedor = self.cadastro_repo.get_fornecedor(fornecedor_id)
        if fornecedor is None or not fornecedor.ativo:
            raise EntidadeNaoEncontradaError("Fornecedor inválido ou inativo.")
        if not itens:
            raise RegraNegocioError("A compra deve conter ao menos um item.")
        if parcelas < 1:
            raise RegraNegocioError("Número de parcelas deve ser >= 1.")

        dt_compra = data_compra or date.today()
        compra = Compra(
            numero=self.repo.proximo_numero(dt_compra.year),
            fornecedor_id=fornecedor.id,
            status=StatusCompra.RASCUNHO.value,
            data_compra=dt_compra,
            valor_total=Decimal("0.00"),
            forma_pagamento=forma_pagamento,
            parcelas=parcelas,
            observacoes=observacoes.strip() if observacoes else None,
            usuario_id=actor.id,
        )

        total = Decimal("0.00")
        for item in itens:
            prod = self.cadastro_repo.get_produto(int(item["produto_id"]))
            if prod is None:
                raise EntidadeNaoEncontradaError(f"Produto #{item['produto_id']} não encontrado.")
            qtd = int(item["quantidade"])
            custo = Decimal(str(item["custo_unitario"])).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if qtd <= 0 or custo < 0:
                raise RegraNegocioError("Quantidade deve ser > 0 e custo >= 0.")
            sub = (Decimal(qtd) * custo).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            total += sub
            compra.itens.append(
                CompraItem(
                    produto_id=prod.id,
                    quantidade=qtd,
                    custo_unitario=custo,
                    subtotal=sub,
                )
            )

        compra.valor_total = total
        self.repo.add(compra)

        if receber_agora:
            self.receber_compra(
                actor,
                compra_id=compra.id,
                primeiro_vencimento=primeiro_vencimento,
                data_recebimento=data_recebimento,
            )

        return compra

    def receber_compra(
        self,
        actor: Usuario,
        *,
        compra_id: int,
        primeiro_vencimento: date | None = None,
        data_recebimento: datetime | None = None,
    ) -> Compra:
        """Integração atômica: Recebe compra → Entrada no Estoque (custo médio) → Contas a Pagar."""
        require_write(actor)
        compra = self.repo.get_compra(compra_id)
        if compra is None:
            raise EntidadeNaoEncontradaError("Compra não encontrada.")
        if compra.status != StatusCompra.RASCUNHO.value:
            raise RegraNegocioError(
                f"Somente compras em RASCUNHO podem ser recebidas (status atual: {compra.status})."
            )

        dt_rec = data_recebimento or utcnow()
        for item in compra.itens:
            self.estoque_service.registrar_entrada(
                actor,
                produto_id=item.produto_id,
                quantidade=item.quantidade,
                tipo=TipoMovimentacaoEstoque.ENTRADA_COMPRA,
                origem_modulo=OrigemModulo.COMPRAS,
                origem_id=compra.id,
                custo_unitario=item.custo_unitario,
                recalcular_custo_medio=True,
                motivo=f"Recebimento da compra {compra.numero}",
                data_movimentacao=dt_rec,
            )

        venc_base = primeiro_vencimento or (compra.data_compra + timedelta(days=30))
        if compra.valor_total > 0:
            self.financeiro_service.gerar_titulos_parcelados(
                actor,
                tipo=TipoTituloFinanceiro.PAGAR,
                origem_modulo=OrigemModulo.COMPRAS,
                origem_id=compra.id,
                categoria="Compra de Peças e Mercadorias",
                descricao_base=f"Compra {compra.numero} — {compra.fornecedor.razao_social}",
                valor_total=compra.valor_total,
                parcelas=compra.parcelas,
                data_emissao=compra.data_compra,
                primeiro_vencimento=venc_base,
                fornecedor_id=compra.fornecedor_id,
                forma_pagamento=compra.forma_pagamento,
            )

        compra.status = StatusCompra.RECEBIDA.value
        compra.data_recebimento = dt_rec
        self.session.flush()
        return compra

    def cancelar_compra(
        self, actor: Usuario, *, compra_id: int, motivo: str = ""
    ) -> Compra:
        compra = self.repo.get_compra(compra_id)
        if compra is None:
            raise EntidadeNaoEncontradaError("Compra não encontrada.")
        if compra.status == StatusCompra.CANCELADA.value:
            return compra

        if compra.status == StatusCompra.RASCUNHO.value:
            require_write(actor)
            compra.status = StatusCompra.CANCELADA.value
            self.session.flush()
            return compra

        # Compra já recebida exige ADMIN e estorna estoque + financeiro atomicamente
        require_admin(actor)
        for item in compra.itens:
            self.estoque_service.registrar_saida(
                actor,
                produto_id=item.produto_id,
                quantidade=item.quantidade,
                tipo=TipoMovimentacaoEstoque.ESTORNO_SAIDA,
                origem_modulo=OrigemModulo.COMPRAS,
                origem_id=compra.id,
                motivo=f"Cancelamento da compra {compra.numero}: {motivo or 'Estorno administrativo'}",
            )

        self.financeiro_service.cancelar_titulos_por_origem(
            actor,
            origem_modulo=OrigemModulo.COMPRAS,
            origem_id=compra.id,
            motivo=f"Cancelamento Compra {compra.numero}",
        )

        compra.status = StatusCompra.CANCELADA.value
        self.session.flush()
        return compra
