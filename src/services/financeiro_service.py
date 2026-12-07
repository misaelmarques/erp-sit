from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session

from src.auth.permissions import require_admin, require_write
from src.models.base import (
    FormaPagamento,
    OrigemModulo,
    StatusTituloFinanceiro,
    TipoContaFinanceira,
    TipoMovimentacaoFinanceira,
    TipoTituloFinanceiro,
    utcnow,
)
from src.models.financeiro import (
    ContaFinanceira,
    MovimentacaoFinanceira,
    TituloFinanceiro,
)
from src.models.usuarios import Usuario
from src.repositories.financeiro_repo import FinanceiroRepository
from src.services.exceptions import (
    ConflitoError,
    EntidadeNaoEncontradaError,
    RegraNegocioError,
)


class FinanceiroService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = FinanceiroRepository(session)

    def garantir_contas_padrao(self) -> list[ContaFinanceira]:
        contas = self.repo.list_contas(only_active=False)
        if contas:
            return contas
        padroes = [
            ContaFinanceira(
                nome="Caixa Balcão",
                tipo=TipoContaFinanceira.CAIXA.value,
                saldo_inicial=Decimal("1000.00"),
                ativo=True,
            ),
            ContaFinanceira(
                nome="Conta Corrente Principal",
                tipo=TipoContaFinanceira.BANCO.value,
                saldo_inicial=Decimal("15000.00"),
                ativo=True,
            ),
        ]
        for c in padroes:
            self.repo.add(c)
        return padroes

    def criar_conta_financeira(
        self,
        actor: Usuario,
        *,
        nome: str,
        tipo: str = TipoContaFinanceira.BANCO.value,
        saldo_inicial: Decimal = Decimal("0.00"),
    ) -> ContaFinanceira:
        require_admin(actor)
        nome_clean = nome.strip()
        if not nome_clean:
            raise RegraNegocioError("Nome da conta financeira é obrigatório.")
        if self.repo.get_conta_by_nome(nome_clean):
            raise ConflitoError(f"Conta '{nome_clean}' já existe.")
        conta = ContaFinanceira(
            nome=nome_clean,
            tipo=tipo,
            saldo_inicial=Decimal(saldo_inicial),
            ativo=True,
        )
        return self.repo.add(conta)

    def gerar_titulos_parcelados(
        self,
        actor: Usuario,
        *,
        tipo: TipoTituloFinanceiro,
        origem_modulo: OrigemModulo,
        origem_id: int | None,
        categoria: str,
        descricao_base: str,
        valor_total: Decimal,
        parcelas: int = 1,
        data_emissao: date | None = None,
        primeiro_vencimento: date | None = None,
        cliente_id: int | None = None,
        fornecedor_id: int | None = None,
        liquidar_imediatamente: bool = False,
        conta_financeira_id: int | None = None,
        forma_pagamento: str = FormaPagamento.PIX.value,
        data_liquidacao: datetime | None = None,
    ) -> list[TituloFinanceiro]:
        require_write(actor)
        total = Decimal(valor_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if total <= 0:
            raise RegraNegocioError("Valor do título financeiro deve ser maior que zero.")
        if parcelas < 1:
            raise RegraNegocioError("Número de parcelas deve ser pelo menos 1.")

        emissao = data_emissao or date.today()
        venc_inicial = primeiro_vencimento or emissao

        valor_parcela_base = (total / Decimal(parcelas)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        titulos: list[TituloFinanceiro] = []
        acumulado = Decimal("0.00")

        for idx in range(1, parcelas + 1):
            if idx < parcelas:
                valor_parcela = valor_parcela_base
                acumulado += valor_parcela
            else:
                valor_parcela = (total - acumulado).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )

            venc = venc_inicial + timedelta(days=30 * (idx - 1))
            desc = (
                f"{descricao_base} ({idx}/{parcelas})"
                if parcelas > 1
                else descricao_base
            )
            titulo = TituloFinanceiro(
                tipo=tipo.value,
                origem_modulo=origem_modulo.value,
                origem_id=origem_id,
                categoria=categoria.strip(),
                descricao=desc,
                cliente_id=cliente_id,
                fornecedor_id=fornecedor_id,
                numero_parcela=idx,
                total_parcelas=parcelas,
                valor_original=valor_parcela,
                valor_pago=Decimal("0.00"),
                data_emissao=emissao,
                data_vencimento=venc,
                status=StatusTituloFinanceiro.ABERTO.value,
                usuario_id=actor.id,
            )
            self.repo.add(titulo)
            titulos.append(titulo)

        if liquidar_imediatamente and parcelas == 1:
            contas = self.garantir_contas_padrao()
            cid = conta_financeira_id or contas[0].id
            self.registrar_baixa(
                actor,
                titulo_id=titulos[0].id,
                valor=titulos[0].valor_original,
                conta_financeira_id=cid,
                forma_pagamento=forma_pagamento,
                data_movimentacao=data_liquidacao,
            )

        return titulos

    def criar_titulo_manual(
        self,
        actor: Usuario,
        *,
        tipo: TipoTituloFinanceiro,
        categoria: str,
        descricao: str,
        valor: Decimal,
        data_vencimento: date,
        parcelas: int = 1,
        cliente_id: int | None = None,
        fornecedor_id: int | None = None,
        data_emissao: date | None = None,
    ) -> list[TituloFinanceiro]:
        return self.gerar_titulos_parcelados(
            actor,
            tipo=tipo,
            origem_modulo=OrigemModulo.MANUAL,
            origem_id=None,
            categoria=categoria,
            descricao_base=descricao.strip(),
            valor_total=valor,
            parcelas=parcelas,
            data_emissao=data_emissao or date.today(),
            primeiro_vencimento=data_vencimento,
            cliente_id=cliente_id,
            fornecedor_id=fornecedor_id,
        )

    def registrar_baixa(
        self,
        actor: Usuario,
        *,
        titulo_id: int,
        valor: Decimal,
        conta_financeira_id: int,
        forma_pagamento: str,
        data_movimentacao: datetime | None = None,
        descricao_extra: str | None = None,
    ) -> MovimentacaoFinanceira:
        require_write(actor)
        titulo = self.repo.get_titulo(titulo_id)
        if titulo is None:
            raise EntidadeNaoEncontradaError("Título financeiro não encontrado.")
        if titulo.status in {
            StatusTituloFinanceiro.LIQUIDADO.value,
            StatusTituloFinanceiro.CANCELADO.value,
        }:
            raise RegraNegocioError(
                f"Título #{titulo.id} já está {titulo.status} e não pode receber baixa."
            )

        conta = self.repo.get_conta(conta_financeira_id)
        if conta is None or not conta.ativo:
            raise EntidadeNaoEncontradaError("Conta financeira inválida ou inativa.")

        valor_baixa = Decimal(valor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if valor_baixa <= 0:
            raise RegraNegocioError("Valor da baixa deve ser maior que zero.")
        if valor_baixa > titulo.valor_em_aberto:
            raise RegraNegocioError(
                f"Valor da baixa ({valor_baixa}) excede o saldo em aberto ({titulo.valor_em_aberto})."
            )

        dt_mov = data_movimentacao or utcnow()
        titulo.valor_pago = (Decimal(titulo.valor_pago) + valor_baixa).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if titulo.valor_pago >= Decimal(titulo.valor_original):
            titulo.status = StatusTituloFinanceiro.LIQUIDADO.value
            titulo.data_liquidacao = dt_mov
        else:
            titulo.status = StatusTituloFinanceiro.PARCIAL.value

        tipo_mov = (
            TipoMovimentacaoFinanceira.ENTRADA.value
            if titulo.tipo == TipoTituloFinanceiro.RECEBER.value
            else TipoMovimentacaoFinanceira.SAIDA.value
        )
        desc = f"Baixa Título #{titulo.id} — {titulo.descricao}"
        if descricao_extra:
            desc = f"{desc} ({descricao_extra.strip()})"

        mov = MovimentacaoFinanceira(
            conta_financeira_id=conta.id,
            titulo_id=titulo.id,
            tipo=tipo_mov,
            categoria=titulo.categoria,
            descricao=desc,
            valor=valor_baixa,
            forma_pagamento=forma_pagamento,
            data_movimentacao=dt_mov,
            conciliado=False,
            usuario_id=actor.id,
            criado_em=dt_mov,
        )
        return self.repo.add(mov)

    def cancelar_titulo(
        self, actor: Usuario, *, titulo_id: int, motivo: str = ""
    ) -> TituloFinanceiro:
        require_admin(actor)
        titulo = self.repo.get_titulo(titulo_id)
        if titulo is None:
            raise EntidadeNaoEncontradaError("Título financeiro não encontrado.")
        if titulo.status == StatusTituloFinanceiro.CANCELADO.value:
            return titulo

        # Se já houve baixa, gera lançamento reverso no fluxo de caixa
        if Decimal(titulo.valor_pago) > 0:
            contas = self.garantir_contas_padrao()
            conta_id = (
                titulo.movimentacoes[-1].conta_financeira_id
                if titulo.movimentacoes
                else contas[0].id
            )
            tipo_reverso = (
                TipoMovimentacaoFinanceira.SAIDA.value
                if titulo.tipo == TipoTituloFinanceiro.RECEBER.value
                else TipoMovimentacaoFinanceira.ENTRADA.value
            )
            self.repo.add(
                MovimentacaoFinanceira(
                    conta_financeira_id=conta_id,
                    titulo_id=titulo.id,
                    tipo=tipo_reverso,
                    categoria="Estorno",
                    descricao=f"Estorno Título #{titulo.id} ({motivo or 'Cancelamento'})",
                    valor=Decimal(titulo.valor_pago),
                    forma_pagamento=FormaPagamento.TRANSFERENCIA.value,
                    data_movimentacao=utcnow(),
                    conciliado=False,
                    usuario_id=actor.id,
                )
            )

        titulo.status = StatusTituloFinanceiro.CANCELADO.value
        self.session.flush()
        return titulo

    def cancelar_titulos_por_origem(
        self,
        actor: Usuario,
        *,
        origem_modulo: OrigemModulo,
        origem_id: int,
        motivo: str = "",
    ) -> list[TituloFinanceiro]:
        require_admin(actor)
        titulos = self.repo.list_titulos(
            origem_modulo=origem_modulo.value, origem_id=origem_id
        )
        for t in titulos:
            if t.status != StatusTituloFinanceiro.CANCELADO.value:
                self.cancelar_titulo(actor, titulo_id=t.id, motivo=motivo)
        return titulos

    def conciliar_movimentacao(
        self, actor: Usuario, *, mov_id: int, conciliado: bool
    ) -> MovimentacaoFinanceira:
        require_admin(actor)
        mov = self.repo.get_movimentacao(mov_id)
        if mov is None:
            raise EntidadeNaoEncontradaError("Movimentação financeira não encontrada.")
        mov.conciliado = conciliado
        mov.conciliado_em = utcnow() if conciliado else None
        mov.conciliado_por_id = actor.id if conciliado else None
        self.session.flush()
        return mov

    def resumo_fluxo_caixa(self) -> dict[str, Decimal | int]:
        from sqlalchemy import case, func, select

        contas = self.garantir_contas_padrao()
        saldos_iniciais = sum((Decimal(c.saldo_inicial) for c in contas), Decimal("0.00"))

        mov_rows = self.session.execute(
            select(
                MovimentacaoFinanceira.tipo,
                func.coalesce(func.sum(MovimentacaoFinanceira.valor), 0),
            ).group_by(MovimentacaoFinanceira.tipo)
        ).all()
        mov_totais = {tipo: Decimal(val or 0) for tipo, val in mov_rows}
        entradas = mov_totais.get(TipoMovimentacaoFinanceira.ENTRADA.value, Decimal("0.00"))
        saidas = mov_totais.get(TipoMovimentacaoFinanceira.SAIDA.value, Decimal("0.00"))
        saldo_atual = saldos_iniciais + entradas - saidas

        hoje = date.today()
        abertos_status = [
            StatusTituloFinanceiro.ABERTO.value,
            StatusTituloFinanceiro.PARCIAL.value,
        ]
        tit_rows = self.session.execute(
            select(
                TituloFinanceiro.tipo,
                func.coalesce(
                    func.sum(TituloFinanceiro.valor_original - TituloFinanceiro.valor_pago), 0
                ),
                func.sum(
                    case((TituloFinanceiro.data_vencimento < hoje, 1), else_=0)
                ),
            )
            .where(TituloFinanceiro.status.in_(abertos_status))
            .group_by(TituloFinanceiro.tipo)
        ).all()

        a_receber = Decimal("0.00")
        a_pagar = Decimal("0.00")
        vencidos = 0
        for tipo, aberto, qtd_venc in tit_rows:
            if tipo == TipoTituloFinanceiro.RECEBER.value:
                a_receber = Decimal(aberto or 0)
            elif tipo == TipoTituloFinanceiro.PAGAR.value:
                a_pagar = Decimal(aberto or 0)
            vencidos += int(qtd_venc or 0)

        return {
            "saldo_atual": saldo_atual,
            "entradas_realizadas": entradas,
            "saidas_realizadas": saidas,
            "a_receber_previsto": a_receber,
            "a_pagar_previsto": a_pagar,
            "saldo_projetado": saldo_atual + a_receber - a_pagar,
            "titulos_vencidos": vencidos,
        }
