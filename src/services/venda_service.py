from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session

from src.auth.permissions import require_admin, require_write
from src.models.base import (
    FormaPagamento,
    OrigemModulo,
    StatusOS,
    StatusVenda,
    TipoMovimentacaoEstoque,
    TipoTituloFinanceiro,
    TipoVenda,
    utcnow,
)
from src.models.operacional import OSHistorico
from src.models.usuarios import Usuario
from src.models.vendas import Venda, VendaItem
from src.repositories.cadastro_repo import CadastroRepository
from src.repositories.os_repo import OSRepository
from src.repositories.venda_repo import VendaRepository
from src.services.estoque_service import EstoqueService
from src.services.exceptions import EntidadeNaoEncontradaError, RegraNegocioError
from src.services.financeiro_service import FinanceiroService


class VendaService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = VendaRepository(session)
        self.cadastro_repo = CadastroRepository(session)
        self.os_repo = OSRepository(session)
        self.estoque_service = EstoqueService(session)
        self.financeiro_service = FinanceiroService(session)

    def criar_venda_direta(
        self,
        actor: Usuario,
        *,
        cliente_id: int,
        itens: list[dict],
        desconto: Decimal = Decimal("0.00"),
        forma_pagamento: str = FormaPagamento.PIX.value,
        parcelas: int = 1,
        observacoes: str | None = None,
        faturar_agora: bool = False,
        liquidar_agora: bool = False,
        conta_financeira_id: int | None = None,
        primeiro_vencimento: date | None = None,
        data_faturamento: datetime | None = None,
    ) -> Venda:
        require_write(actor)
        cliente = self.cadastro_repo.get_cliente(cliente_id)
        if cliente is None or not cliente.ativo:
            raise EntidadeNaoEncontradaError("Cliente inválido ou inativo.")
        if not itens:
            raise RegraNegocioError("A venda/orçamento deve conter ao menos um item.")
        if parcelas < 1:
            raise RegraNegocioError("Parcelas devem ser >= 1.")

        dt_ref = data_faturamento or utcnow()
        venda = Venda(
            numero=self.repo.proximo_numero(dt_ref.year),
            cliente_id=cliente.id,
            os_id=None,
            tipo=TipoVenda.VENDA_DIRETA.value,
            status=StatusVenda.ORCAMENTO.value,
            forma_pagamento=forma_pagamento,
            parcelas=parcelas,
            observacoes=observacoes.strip() if observacoes else None,
            usuario_id=actor.id,
            criado_em=dt_ref,
        )

        subtotal = Decimal("0.00")
        for it in itens:
            prod = self.cadastro_repo.get_produto(int(it["produto_id"]))
            if prod is None or not prod.ativo:
                raise EntidadeNaoEncontradaError(f"Produto #{it['produto_id']} inválido.")
            qtd = int(it["quantidade"])
            v_unit = Decimal(str(it.get("valor_unitario", prod.preco_venda))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if qtd <= 0 or v_unit < 0:
                raise RegraNegocioError("Quantidade deve ser > 0 e valor unitário >= 0.")
            sub = (Decimal(qtd) * v_unit).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            subtotal += sub
            venda.itens.append(
                VendaItem(
                    produto_id=prod.id,
                    descricao=f"{prod.sku} — {prod.nome}",
                    quantidade=qtd,
                    valor_unitario=v_unit,
                    custo_unitario_snapshot=Decimal(prod.preco_custo),
                    subtotal=sub,
                )
            )

        desc = Decimal(desconto).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if desc < 0 or desc > subtotal:
            raise RegraNegocioError("Desconto deve estar entre R$ 0,00 e o subtotal.")

        venda.subtotal = subtotal
        venda.desconto = desc
        venda.valor_total = (subtotal - desc).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        self.repo.add(venda)

        if faturar_agora:
            self.faturar_venda(
                actor,
                venda_id=venda.id,
                liquidar_agora=liquidar_agora,
                conta_financeira_id=conta_financeira_id,
                primeiro_vencimento=primeiro_vencimento,
                data_faturamento=dt_ref,
            )

        return venda

    def faturar_venda(
        self,
        actor: Usuario,
        *,
        venda_id: int,
        liquidar_agora: bool = False,
        conta_financeira_id: int | None = None,
        primeiro_vencimento: date | None = None,
        data_faturamento: datetime | None = None,
    ) -> Venda:
        """Integração atômica: Fatura orçamento/venda → Baixa Estoque → Gera Contas a Receber."""
        require_write(actor)
        venda = self.repo.get_venda(venda_id)
        if venda is None:
            raise EntidadeNaoEncontradaError("Venda não encontrada.")
        if venda.status != StatusVenda.ORCAMENTO.value:
            raise RegraNegocioError(
                f"Somente orçamentos podem ser faturados (status atual: {venda.status})."
            )

        dt_fat = data_faturamento or utcnow()
        for item in venda.itens:
            if item.produto_id is not None:
                prod = self.cadastro_repo.get_produto(item.produto_id)
                if prod is not None:
                    item.custo_unitario_snapshot = Decimal(prod.preco_custo)
                self.estoque_service.registrar_saida(
                    actor,
                    produto_id=item.produto_id,
                    quantidade=item.quantidade,
                    tipo=TipoMovimentacaoEstoque.SAIDA_VENDA,
                    origem_modulo=OrigemModulo.VENDAS,
                    origem_id=venda.id,
                    motivo=f"Faturamento da venda {venda.numero}",
                    data_movimentacao=dt_fat,
                )

        venda.status = StatusVenda.FATURADA.value
        venda.faturada_em = dt_fat

        if venda.valor_total > 0:
            self.financeiro_service.gerar_titulos_parcelados(
                actor,
                tipo=TipoTituloFinanceiro.RECEBER,
                origem_modulo=OrigemModulo.VENDAS,
                origem_id=venda.id,
                categoria="Venda de Peças e Acessórios",
                descricao_base=f"Venda {venda.numero} — {venda.cliente.nome}",
                valor_total=venda.valor_total,
                parcelas=venda.parcelas,
                data_emissao=dt_fat.date(),
                primeiro_vencimento=primeiro_vencimento or dt_fat.date(),
                cliente_id=venda.cliente_id,
                liquidar_imediatamente=liquidar_agora and venda.parcelas == 1,
                conta_financeira_id=conta_financeira_id,
                forma_pagamento=venda.forma_pagamento,
                data_liquidacao=dt_fat,
            )

        self.session.flush()
        return venda

    def faturar_ordem_servico(
        self,
        actor: Usuario,
        *,
        os_id: int,
        forma_pagamento: str = FormaPagamento.PIX.value,
        parcelas: int = 1,
        liquidar_agora: bool = False,
        conta_financeira_id: int | None = None,
        primeiro_vencimento: date | None = None,
        data_faturamento: datetime | None = None,
    ) -> Venda:
        """Integração atômica: OS CONCLUIDA → Cria Venda (FATURAMENTO_OS) → Gera Contas a Receber."""
        require_write(actor)
        os_obj = self.os_repo.get_os(os_id)
        if os_obj is None:
            raise EntidadeNaoEncontradaError("Ordem de Serviço não encontrada.")
        if os_obj.status != StatusOS.CONCLUIDA.value:
            raise RegraNegocioError(
                f"Somente OS CONCLUIDA pode ser faturada (status atual: {os_obj.status})."
            )
        if self.repo.get_venda_by_os(os_obj.id) is not None:
            raise RegraNegocioError("Esta Ordem de Serviço já possui venda vinculada.")
        if not os_obj.servicos and not os_obj.pecas:
            raise RegraNegocioError("Adicione ao menos um serviço ou peça antes de faturar a OS.")

        dt_fat = data_faturamento or utcnow()
        subtotal = (Decimal(os_obj.valor_servicos) + Decimal(os_obj.valor_pecas)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        venda = Venda(
            numero=self.repo.proximo_numero(dt_fat.year),
            cliente_id=os_obj.cliente_id,
            os_id=os_obj.id,
            tipo=TipoVenda.FATURAMENTO_OS.value,
            status=StatusVenda.FATURADA.value,
            subtotal=subtotal,
            desconto=Decimal(os_obj.desconto),
            valor_total=Decimal(os_obj.valor_total),
            forma_pagamento=forma_pagamento,
            parcelas=parcelas,
            observacoes=f"Faturamento automático da {os_obj.numero} ({os_obj.equipamento.descricao_curta})",
            faturada_em=dt_fat,
            usuario_id=actor.id,
            criado_em=dt_fat,
        )

        for s in os_obj.servicos:
            venda.itens.append(
                VendaItem(
                    servico_id=s.servico_id,
                    descricao=f"[Serviço] {s.servico.nome}",
                    quantidade=s.quantidade,
                    valor_unitario=s.valor_unitario,
                    custo_unitario_snapshot=Decimal("0.00"),
                    subtotal=s.subtotal,
                )
            )
        for p in os_obj.pecas:
            venda.itens.append(
                VendaItem(
                    produto_id=p.produto_id,
                    descricao=f"[Peça OS] {p.produto.sku} — {p.produto.nome}",
                    quantidade=p.quantidade,
                    valor_unitario=p.valor_unitario,
                    custo_unitario_snapshot=p.custo_unitario_snapshot,
                    subtotal=p.subtotal,
                )
            )

        self.repo.add(venda)

        os_obj.status = StatusOS.FATURADA.value
        os_obj.historico.append(
            OSHistorico(
                os_id=os_obj.id,
                status_anterior=StatusOS.CONCLUIDA.value,
                status_novo=StatusOS.FATURADA.value,
                observacao=f"Faturada via venda {venda.numero}",
                usuario_id=actor.id,
                criado_em=dt_fat,
            )
        )

        if venda.valor_total > 0:
            self.financeiro_service.gerar_titulos_parcelados(
                actor,
                tipo=TipoTituloFinanceiro.RECEBER,
                origem_modulo=OrigemModulo.OPERACIONAL,
                origem_id=venda.id,
                categoria="Prestação de Serviços (OS)",
                descricao_base=f"Faturamento {os_obj.numero} / {venda.numero} — {os_obj.cliente.nome}",
                valor_total=venda.valor_total,
                parcelas=parcelas,
                data_emissao=dt_fat.date(),
                primeiro_vencimento=primeiro_vencimento or dt_fat.date(),
                cliente_id=os_obj.cliente_id,
                liquidar_imediatamente=liquidar_agora and parcelas == 1,
                conta_financeira_id=conta_financeira_id,
                forma_pagamento=forma_pagamento,
                data_liquidacao=dt_fat,
            )

        self.session.flush()
        return venda

    def cancelar_venda(
        self, actor: Usuario, *, venda_id: int, motivo: str = ""
    ) -> Venda:
        venda = self.repo.get_venda(venda_id)
        if venda is None:
            raise EntidadeNaoEncontradaError("Venda não encontrada.")
        if venda.status == StatusVenda.CANCELADA.value:
            return venda

        if venda.status == StatusVenda.ORCAMENTO.value:
            require_write(actor)
            venda.status = StatusVenda.CANCELADA.value
            self.session.flush()
            return venda

        # Venda faturada exige ADMIN para estorno de estoque e financeiro
        require_admin(actor)

        if venda.tipo == TipoVenda.VENDA_DIRETA.value:
            for item in venda.itens:
                if item.produto_id is not None:
                    self.estoque_service.registrar_entrada(
                        actor,
                        produto_id=item.produto_id,
                        quantidade=item.quantidade,
                        tipo=TipoMovimentacaoEstoque.ESTORNO_ENTRADA,
                        origem_modulo=OrigemModulo.VENDAS,
                        origem_id=venda.id,
                        custo_unitario=item.custo_unitario_snapshot,
                        motivo=f"Cancelamento venda {venda.numero}: {motivo or 'Estorno'}",
                    )

        origem_fin = (
            OrigemModulo.OPERACIONAL
            if venda.tipo == TipoVenda.FATURAMENTO_OS.value
            else OrigemModulo.VENDAS
        )
        self.financeiro_service.cancelar_titulos_por_origem(
            actor,
            origem_modulo=origem_fin,
            origem_id=venda.id,
            motivo=f"Cancelamento Venda {venda.numero}",
        )

        if venda.os_id is not None:
            os_obj = self.os_repo.get_os(venda.os_id)
            if os_obj is not None:
                if os_obj.status == StatusOS.FATURADA.value:
                    os_obj.status = StatusOS.CONCLUIDA.value
                    os_obj.historico.append(
                        OSHistorico(
                            os_id=os_obj.id,
                            status_anterior=StatusOS.FATURADA.value,
                            status_novo=StatusOS.CONCLUIDA.value,
                            observacao=f"Faturamento {venda.numero} cancelado: {motivo or 'Estorno'}",
                            usuario_id=actor.id,
                        )
                    )
                marcador = f"[Estorno da {os_obj.numero}]"
                obs_atual = (venda.observacoes or "").strip()
                if marcador not in obs_atual:
                    venda.observacoes = (
                        f"{obs_atual} {marcador}".strip() if obs_atual else marcador
                    )
            venda.os_id = None

        venda.status = StatusVenda.CANCELADA.value
        self.session.flush()
        return venda
