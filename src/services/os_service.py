from __future__ import annotations

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session

from src.auth.permissions import require_write
from src.models.base import (
    OrigemModulo,
    PrioridadeOS,
    StatusOS,
    TipoMovimentacaoEstoque,
    utcnow,
)
from src.models.operacional import OrdemServico, OSHistorico, OSPeca, OSServico
from src.models.usuarios import Usuario
from src.repositories.cadastro_repo import CadastroRepository
from src.repositories.os_repo import OSRepository
from src.services.estoque_service import EstoqueService
from src.services.exceptions import EntidadeNaoEncontradaError, RegraNegocioError

TRANSICOES_PERMITIDAS: dict[str, set[str]] = {
    StatusOS.ABERTA.value: {
        StatusOS.EM_DIAGNOSTICO.value,
        StatusOS.AGUARDANDO_APROVACAO.value,
        StatusOS.EM_EXECUCAO.value,
    },
    StatusOS.EM_DIAGNOSTICO.value: {
        StatusOS.AGUARDANDO_APROVACAO.value,
        StatusOS.EM_EXECUCAO.value,
        StatusOS.CONCLUIDA.value,
    },
    StatusOS.AGUARDANDO_APROVACAO.value: {
        StatusOS.EM_EXECUCAO.value,
        StatusOS.EM_DIAGNOSTICO.value,
    },
    StatusOS.EM_EXECUCAO.value: {
        StatusOS.AGUARDANDO_APROVACAO.value,
        StatusOS.CONCLUIDA.value,
    },
    StatusOS.CONCLUIDA.value: {
        StatusOS.EM_EXECUCAO.value,
    },
    StatusOS.FATURADA.value: set(),
    StatusOS.CANCELADA.value: set(),
}


class OSService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = OSRepository(session)
        self.cadastro_repo = CadastroRepository(session)
        self.estoque_service = EstoqueService(session)

    def _recalcular_totais(self, os_obj: OrdemServico) -> None:
        v_serv = sum((Decimal(s.subtotal) for s in os_obj.servicos), Decimal("0.00"))
        v_pecas = sum((Decimal(p.subtotal) for p in os_obj.pecas), Decimal("0.00"))
        bruto = v_serv + v_pecas
        desconto = min(Decimal(os_obj.desconto), bruto)
        os_obj.valor_servicos = v_serv.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        os_obj.valor_pecas = v_pecas.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        os_obj.desconto = desconto.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        os_obj.valor_total = (bruto - desconto).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        self.session.flush()

    def _garantir_editavel(self, os_obj: OrdemServico) -> None:
        if os_obj.status in {StatusOS.FATURADA.value, StatusOS.CANCELADA.value}:
            raise RegraNegocioError(
                f"OS {os_obj.numero} está {os_obj.status} e não pode ser alterada."
            )

    def abrir_os(
        self,
        actor: Usuario,
        *,
        cliente_id: int,
        equipamento_id: int,
        defeito_relatado: str,
        prioridade: str = PrioridadeOS.NORMAL.value,
        tecnico_id: int | None = None,
        aberta_em: datetime | None = None,
    ) -> OrdemServico:
        require_write(actor)
        cliente = self.cadastro_repo.get_cliente(cliente_id)
        if cliente is None or not cliente.ativo:
            raise EntidadeNaoEncontradaError("Cliente inválido ou inativo.")

        eq = self.cadastro_repo.get_equipamento(equipamento_id)
        if eq is None or not eq.ativo:
            raise EntidadeNaoEncontradaError("Equipamento inválido ou inativo.")
        if eq.cliente_id != cliente.id:
            raise RegraNegocioError("O equipamento selecionado não pertence ao cliente informado.")
        if not defeito_relatado.strip():
            raise RegraNegocioError("Descrição do defeito relatado é obrigatória.")

        dt_abertura = aberta_em or utcnow()
        os_obj = OrdemServico(
            numero=self.repo.proximo_numero(dt_abertura.year),
            cliente_id=cliente.id,
            equipamento_id=eq.id,
            tecnico_id=tecnico_id or actor.id,
            status=StatusOS.ABERTA.value,
            prioridade=prioridade,
            defeito_relatado=defeito_relatado.strip(),
            aberta_em=dt_abertura,
            criado_por_id=actor.id,
        )
        self.repo.add(os_obj)
        os_obj.historico.append(
            OSHistorico(
                os_id=os_obj.id,
                status_anterior=None,
                status_novo=StatusOS.ABERTA.value,
                observacao="Abertura da Ordem de Serviço",
                usuario_id=actor.id,
                criado_em=dt_abertura,
            )
        )
        self.session.flush()
        return os_obj

    def atualizar_status(
        self,
        actor: Usuario,
        *,
        os_id: int,
        novo_status: str,
        diagnostico_tecnico: str | None = None,
        solucao_aplicada: str | None = None,
        observacao: str = "",
        timestamp: datetime | None = None,
    ) -> OrdemServico:
        require_write(actor)
        os_obj = self.repo.get_os(os_id)
        if os_obj is None:
            raise EntidadeNaoEncontradaError("Ordem de Serviço não encontrada.")
        self._garantir_editavel(os_obj)

        if novo_status == StatusOS.FATURADA.value:
            raise RegraNegocioError(
                "Use a ação de Faturar OS para gerar a Venda e o lançamento financeiro."
            )
        if novo_status == StatusOS.CANCELADA.value:
            return self.cancelar_os(actor, os_id=os_id, motivo=observacao)

        if novo_status != os_obj.status:
            permitidos = TRANSICOES_PERMITIDAS.get(os_obj.status, set())
            if novo_status not in permitidos:
                raise RegraNegocioError(
                    f"Transição de status inválida: {os_obj.status} → {novo_status}."
                )

        ts = timestamp or utcnow()
        status_anterior = os_obj.status

        if diagnostico_tecnico is not None:
            os_obj.diagnostico_tecnico = diagnostico_tecnico.strip() or None
        if solucao_aplicada is not None:
            os_obj.solucao_aplicada = solucao_aplicada.strip() or None

        if novo_status == StatusOS.EM_EXECUCAO.value and os_obj.iniciada_em is None:
            os_obj.iniciada_em = ts
        if novo_status == StatusOS.CONCLUIDA.value:
            os_obj.concluida_em = ts

        if novo_status != status_anterior:
            os_obj.status = novo_status
            os_obj.historico.append(
                OSHistorico(
                    os_id=os_obj.id,
                    status_anterior=status_anterior,
                    status_novo=novo_status,
                    observacao=observacao.strip() or f"Alteração para {novo_status}",
                    usuario_id=actor.id,
                    criado_em=ts,
                )
            )
        self.session.flush()
        return os_obj

    def adicionar_servico(
        self,
        actor: Usuario,
        *,
        os_id: int,
        servico_id: int,
        quantidade: int = 1,
        valor_unitario: Decimal | None = None,
    ) -> OSServico:
        require_write(actor)
        os_obj = self.repo.get_os(os_id)
        if os_obj is None:
            raise EntidadeNaoEncontradaError("Ordem de Serviço não encontrada.")
        self._garantir_editavel(os_obj)

        srv = self.cadastro_repo.get_servico(servico_id)
        if srv is None or not srv.ativo:
            raise EntidadeNaoEncontradaError("Serviço inválido ou inativo.")
        if quantidade <= 0:
            raise RegraNegocioError("Quantidade deve ser maior que zero.")

        v_unit = (
            Decimal(valor_unitario)
            if valor_unitario is not None
            else Decimal(srv.preco_padrao)
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if v_unit < 0:
            raise RegraNegocioError("Valor unitário não pode ser negativo.")

        item = OSServico(
            os_id=os_obj.id,
            servico_id=srv.id,
            quantidade=quantidade,
            valor_unitario=v_unit,
            subtotal=(Decimal(quantidade) * v_unit).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            ),
        )
        os_obj.servicos.append(item)
        self._recalcular_totais(os_obj)
        return item

    def remover_servico(self, actor: Usuario, *, os_id: int, os_servico_id: int) -> None:
        require_write(actor)
        os_obj = self.repo.get_os(os_id)
        if os_obj is None:
            raise EntidadeNaoEncontradaError("Ordem de Serviço não encontrada.")
        self._garantir_editavel(os_obj)

        alvo = next((s for s in os_obj.servicos if s.id == os_servico_id), None)
        if alvo is None:
            raise EntidadeNaoEncontradaError("Serviço não encontrado na OS.")

        os_obj.servicos.remove(alvo)
        self.session.delete(alvo)
        self._recalcular_totais(os_obj)

    def adicionar_peca(
        self,
        actor: Usuario,
        *,
        os_id: int,
        produto_id: int,
        quantidade: int = 1,
        valor_unitario: Decimal | None = None,
        timestamp: datetime | None = None,
    ) -> OSPeca:
        """Integração atômica: aplica peça na OS e baixa imediatamente no Estoque (SAIDA_OS)."""
        require_write(actor)
        os_obj = self.repo.get_os(os_id)
        if os_obj is None:
            raise EntidadeNaoEncontradaError("Ordem de Serviço não encontrada.")
        self._garantir_editavel(os_obj)

        prod = self.cadastro_repo.get_produto(produto_id)
        if prod is None or not prod.ativo:
            raise EntidadeNaoEncontradaError("Produto/peça inválido ou inativo.")
        if quantidade <= 0:
            raise RegraNegocioError("Quantidade deve ser maior que zero.")

        # Baixa atômica no estoque (lança EstoqueInsuficienteError se faltar saldo)
        self.estoque_service.registrar_saida(
            actor,
            produto_id=prod.id,
            quantidade=quantidade,
            tipo=TipoMovimentacaoEstoque.SAIDA_OS,
            origem_modulo=OrigemModulo.OPERACIONAL,
            origem_id=os_obj.id,
            motivo=f"Peça aplicada na {os_obj.numero}",
            data_movimentacao=timestamp,
        )

        v_unit = (
            Decimal(valor_unitario)
            if valor_unitario is not None
            else Decimal(prod.preco_venda)
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        item = OSPeca(
            os_id=os_obj.id,
            produto_id=prod.id,
            quantidade=quantidade,
            valor_unitario=v_unit,
            custo_unitario_snapshot=Decimal(prod.preco_custo),
            subtotal=(Decimal(quantidade) * v_unit).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            ),
            baixado_estoque=True,
            criado_em=timestamp or utcnow(),
        )
        os_obj.pecas.append(item)
        self._recalcular_totais(os_obj)
        return item

    def remover_peca(self, actor: Usuario, *, os_id: int, os_peca_id: int) -> None:
        require_write(actor)
        os_obj = self.repo.get_os(os_id)
        if os_obj is None:
            raise EntidadeNaoEncontradaError("Ordem de Serviço não encontrada.")
        self._garantir_editavel(os_obj)

        alvo = next((p for p in os_obj.pecas if p.id == os_peca_id), None)
        if alvo is None:
            raise EntidadeNaoEncontradaError("Peça não encontrada na OS.")

        if alvo.baixado_estoque:
            self.estoque_service.registrar_entrada(
                actor,
                produto_id=alvo.produto_id,
                quantidade=alvo.quantidade,
                tipo=TipoMovimentacaoEstoque.ESTORNO_ENTRADA,
                origem_modulo=OrigemModulo.OPERACIONAL,
                origem_id=os_obj.id,
                custo_unitario=alvo.custo_unitario_snapshot,
                motivo=f"Remoção de peça da {os_obj.numero}",
            )

        os_obj.pecas.remove(alvo)
        self.session.delete(alvo)
        self._recalcular_totais(os_obj)

    def aplicar_desconto(
        self, actor: Usuario, *, os_id: int, desconto: Decimal
    ) -> OrdemServico:
        require_write(actor)
        os_obj = self.repo.get_os(os_id)
        if os_obj is None:
            raise EntidadeNaoEncontradaError("Ordem de Serviço não encontrada.")
        self._garantir_editavel(os_obj)
        desc = Decimal(desconto).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        bruto = Decimal(os_obj.valor_servicos) + Decimal(os_obj.valor_pecas)
        if desc < 0 or desc > bruto:
            raise RegraNegocioError("Desconto deve estar entre R$ 0,00 e o valor bruto da OS.")
        os_obj.desconto = desc
        self._recalcular_totais(os_obj)
        return os_obj

    def cancelar_os(
        self, actor: Usuario, *, os_id: int, motivo: str = ""
    ) -> OrdemServico:
        require_write(actor)
        os_obj = self.repo.get_os(os_id)
        if os_obj is None:
            raise EntidadeNaoEncontradaError("Ordem de Serviço não encontrada.")
        if os_obj.status == StatusOS.FATURADA.value:
            raise RegraNegocioError(
                "OS já faturada. Cancele primeiro a venda correspondente no módulo de Vendas."
            )
        if os_obj.status == StatusOS.CANCELADA.value:
            return os_obj

        # Devolve ao estoque todas as peças baixadas nesta OS
        for peca in os_obj.pecas:
            if peca.baixado_estoque:
                self.estoque_service.registrar_entrada(
                    actor,
                    produto_id=peca.produto_id,
                    quantidade=peca.quantidade,
                    tipo=TipoMovimentacaoEstoque.ESTORNO_ENTRADA,
                    origem_modulo=OrigemModulo.OPERACIONAL,
                    origem_id=os_obj.id,
                    custo_unitario=peca.custo_unitario_snapshot,
                    motivo=f"Cancelamento da {os_obj.numero}: {motivo or 'Estorno de peça'}",
                )
                peca.baixado_estoque = False

        status_ant = os_obj.status
        os_obj.status = StatusOS.CANCELADA.value
        os_obj.historico.append(
            OSHistorico(
                os_id=os_obj.id,
                status_anterior=status_ant,
                status_novo=StatusOS.CANCELADA.value,
                observacao=motivo.strip() or "OS cancelada",
                usuario_id=actor.id,
            )
        )
        self.session.flush()
        return os_obj
