from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from src.auth.permissions import update_user_access
from src.models.base import (
    FormaPagamento,
    OrigemModulo,
    PerfilUsuario,
    StatusCompra,
    StatusOS,
    StatusTituloFinanceiro,
    StatusVenda,
    TipoTituloFinanceiro,
)
from src.repositories.cadastro_repo import CadastroRepository
from src.repositories.estoque_repo import EstoqueRepository
from src.repositories.financeiro_repo import FinanceiroRepository
from src.services.cadastro_service import CadastroService
from src.services.compra_service import CompraService
from src.services.comprovante_service import gerar_pdf_os, gerar_pdf_venda
from src.services.estoque_service import EstoqueService
from src.services.exceptions import (
    EstoqueInsuficienteError,
    PermissaoError,
    RegraNegocioError,
)
from src.services.financeiro_service import FinanceiroService
from src.services.os_service import OSService
from src.services.venda_service import VendaService


def test_rbac_bloqueia_visualizador_e_acoes_admin(db_session, usuarios):
    cad = CadastroService(db_session)
    with pytest.raises(PermissaoError):
        cad.criar_cliente(usuarios["viewer"], nome="Cliente Bloqueado")

    cli = cad.criar_cliente(usuarios["operador"], nome="Cliente Permitido")
    with pytest.raises(PermissaoError):
        cad.alterar_status_cliente(usuarios["operador"], cli.id, False)

    cad.alterar_status_cliente(usuarios["admin"], cli.id, False)
    assert cli.ativo is False

    # Admin pode promover/alterar perfil de outro usuário
    alvo = update_user_access(
        db_session,
        actor=usuarios["admin"],
        target_user_id=usuarios["viewer"].id,
        perfil=PerfilUsuario.OPERADOR.value,
        ativo=True,
    )
    assert alvo.perfil == PerfilUsuario.OPERADOR.value


def test_fluxo_completo_compra_estoque_custo_medio_e_financeiro(db_session, usuarios):
    admin = usuarios["admin"]
    operador = usuarios["operador"]
    cad = CadastroService(db_session)
    cmp_svc = CompraService(db_session)
    fin_svc = FinanceiroService(db_session)
    fin_svc.garantir_contas_padrao()

    cat = cad.criar_categoria(admin, nome="SSDs")
    forn = cad.criar_fornecedor(admin, razao_social="Fornecedor Alfa LTDA")
    prod = cad.criar_produto(
        admin,
        sku="SSD-500",
        nome="SSD 500GB",
        categoria_id=cat.id,
        preco_custo=Decimal("100.00"),
        preco_venda=Decimal("250.00"),
    )

    # 1ª compra: 2 unidades a R$ 100 -> estoque=2, custo médio=100
    c1 = cmp_svc.criar_compra(
        operador,
        fornecedor_id=forn.id,
        itens=[{"produto_id": prod.id, "quantidade": 2, "custo_unitario": Decimal("100.00")}],
        parcelas=2,
        receber_agora=True,
    )
    assert c1.status == StatusCompra.RECEBIDA.value
    assert prod.estoque_atual == 2
    assert prod.preco_custo == Decimal("100.00")

    # 2ª compra: 2 unidades a R$ 140 -> estoque=4, custo médio=(200+280)/4 = 120.00
    c2 = cmp_svc.criar_compra(
        operador,
        fornecedor_id=forn.id,
        itens=[{"produto_id": prod.id, "quantidade": 2, "custo_unitario": Decimal("140.00")}],
        parcelas=1,
        receber_agora=True,
    )
    assert prod.estoque_atual == 4
    assert prod.preco_custo == Decimal("120.00")

    # Financeiro gerou 2 parcelas de R$ 100 para c1 e 1 parcela de R$ 280 para c2
    fin_repo = FinanceiroRepository(db_session)
    titulos_c1 = fin_repo.list_titulos(origem_modulo=OrigemModulo.COMPRAS.value, origem_id=c1.id)
    assert len(titulos_c1) == 2
    assert sum(t.valor_original for t in titulos_c1) == Decimal("200.00")

    # Baixa parcial + liquidação + conciliação
    conta = fin_repo.list_contas()[0]
    mov1 = fin_svc.registrar_baixa(
        operador,
        titulo_id=titulos_c1[0].id,
        valor=Decimal("40.00"),
        conta_financeira_id=conta.id,
        forma_pagamento=FormaPagamento.PIX.value,
    )
    assert titulos_c1[0].status == StatusTituloFinanceiro.PARCIAL.value
    assert titulos_c1[0].valor_em_aberto == Decimal("60.00")

    fin_svc.registrar_baixa(
        operador,
        titulo_id=titulos_c1[0].id,
        valor=Decimal("60.00"),
        conta_financeira_id=conta.id,
        forma_pagamento=FormaPagamento.PIX.value,
    )
    assert titulos_c1[0].status == StatusTituloFinanceiro.LIQUIDADO.value

    # Operador não pode conciliar; Admin pode
    with pytest.raises(PermissaoError):
        fin_svc.conciliar_movimentacao(operador, mov_id=mov1.id, conciliado=True)
    fin_svc.conciliar_movimentacao(admin, mov_id=mov1.id, conciliado=True)
    assert mov1.conciliado is True

    # Cancelamento de compra recebida (ADMIN) estorna estoque e títulos
    cmp_svc.cancelar_compra(admin, compra_id=c2.id, motivo="Devolução ao fornecedor")
    assert c2.status == StatusCompra.CANCELADA.value
    assert prod.estoque_atual == 2


def test_fluxo_completo_os_estoque_faturamento_venda_financeiro_e_pdf(db_session, usuarios):
    admin = usuarios["admin"]
    operador = usuarios["operador"]
    cad = CadastroService(db_session)
    est_svc = EstoqueService(db_session)
    os_svc = OSService(db_session)
    vnd_svc = VendaService(db_session)
    fin_svc = FinanceiroService(db_session)
    contas = fin_svc.garantir_contas_padrao()

    cli = cad.criar_cliente(operador, nome="João Silva")
    eq = cad.criar_equipamento(
        operador, cliente_id=cli.id, tipo="Notebook", marca="Dell", modelo="Latitude 5420"
    )
    cat = cad.criar_categoria(operador, nome="Memórias")
    peca = cad.criar_produto(
        operador,
        sku="RAM-16G",
        nome="RAM 16GB DDR4",
        categoria_id=cat.id,
        preco_custo=Decimal("180.00"),
        preco_venda=Decimal("320.00"),
    )
    srv = cad.criar_servico(
        operador, codigo="SRV-UPG", nome="Upgrade de Memória", preco_padrao=Decimal("100.00")
    )

    # Estoque zerado deve impedir aplicação de peça na OS
    os_obj = os_svc.abrir_os(
        operador,
        cliente_id=cli.id,
        equipamento_id=eq.id,
        defeito_relatado="Lentidão severa",
    )
    with pytest.raises(EstoqueInsuficienteError):
        os_svc.adicionar_peca(operador, os_id=os_obj.id, produto_id=peca.id, quantidade=1)

    # Ajusta inventário para 3 unidades
    est_svc.ajustar_inventario(operador, produto_id=peca.id, nova_quantidade=3, motivo="Saldo inicial")
    assert peca.estoque_atual == 3

    # Aplica serviço e peça na OS -> baixa estoque para 2
    os_svc.adicionar_servico(operador, os_id=os_obj.id, servico_id=srv.id)
    os_peca = os_svc.adicionar_peca(operador, os_id=os_obj.id, produto_id=peca.id, quantidade=1)
    assert peca.estoque_atual == 2
    assert os_peca.custo_unitario_snapshot == Decimal("180.00")
    assert os_obj.valor_total == Decimal("420.00")

    # Conclui e fatura OS -> gera Venda + Conta a Receber liquidada + PDF válido
    os_svc.atualizar_status(operador, os_id=os_obj.id, novo_status=StatusOS.EM_EXECUCAO.value)
    os_svc.atualizar_status(
        operador,
        os_id=os_obj.id,
        novo_status=StatusOS.CONCLUIDA.value,
        solucao_aplicada="Upgrade concluído.",
    )
    venda_os = vnd_svc.faturar_ordem_servico(
        operador,
        os_id=os_obj.id,
        forma_pagamento=FormaPagamento.PIX.value,
        parcelas=1,
        liquidar_agora=True,
        conta_financeira_id=contas[1].id,
    )

    assert os_obj.status == StatusOS.FATURADA.value
    assert venda_os.status == StatusVenda.FATURADA.value
    assert venda_os.valor_total == Decimal("420.00")
    # Estoque NÃO foi baixado em duplicidade (continua 2)
    assert peca.estoque_atual == 2
    # Histórico SLA gravou ABERTA → EM_EXECUCAO → CONCLUIDA → FATURADA
    assert len(os_obj.historico) == 4

    # Verifica geração de PDFs (cabeçalho %PDF-)
    pdf_venda = gerar_pdf_venda(venda_os)
    pdf_os = gerar_pdf_os(os_obj)
    assert pdf_venda.startswith(b"%PDF-")
    assert pdf_os.startswith(b"%PDF-")

    # Venda direta: Orçamento não mexe no estoque; Faturar baixa estoque e gera Financeiro
    orc = vnd_svc.criar_venda_direta(
        operador,
        cliente_id=cli.id,
        itens=[{"produto_id": peca.id, "quantidade": 2}],
        desconto=Decimal("20.00"),
        faturar_agora=False,
    )
    assert orc.status == StatusVenda.ORCAMENTO.value
    assert peca.estoque_atual == 2

    vnd_svc.faturar_venda(operador, venda_id=orc.id, liquidar_agora=False)
    assert orc.status == StatusVenda.FATURADA.value
    assert orc.valor_total == Decimal("620.00")
    assert peca.estoque_atual == 0

    # Cancelar venda direta faturada (ADMIN) devolve estoque para 2
    vnd_svc.cancelar_venda(admin, venda_id=orc.id, motivo="Desistência do cliente")
    assert orc.status == StatusVenda.CANCELADA.value
    assert peca.estoque_atual == 2

    # Ledger de estoque registrou todas as movimentações sem sobrescrever histórico
    movs = EstoqueRepository(db_session).list_movimentacoes(produto_id=peca.id)
    assert len(movs) == 4  # AJUSTE_ENTRADA, SAIDA_OS, SAIDA_VENDA, ESTORNO_ENTRADA
