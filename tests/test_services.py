from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from src.models import (
    FormaPagamento,
    OrigemModulo,
    StatusCompra,
    StatusOS,
    StatusTituloFinanceiro,
    StatusVenda,
    TipoContaFinanceira,
    TipoMovimentacaoEstoque,
    TipoMovimentacaoFinanceira,
    TipoPessoa,
    TipoProduto,
    TipoTituloFinanceiro,
)
from src.repositories.estoque_repo import EstoqueRepository
from src.repositories.financeiro_repo import FinanceiroRepository
from src.services.cadastro_service import CadastroService
from src.services.compra_service import CompraService
from src.services.comprovante_service import _safe, gerar_pdf_os, gerar_pdf_venda
from src.services.estoque_service import EstoqueService
from src.services.exceptions import (
    ConflitoError,
    EntidadeNaoEncontradaError,
    EstoqueInsuficienteError,
    RegraNegocioError,
)
from src.services.financeiro_service import FinanceiroService
from src.services.os_service import OSService
from src.services.venda_service import VendaService


# ---------------------------------------------------------------------------
# CadastroService
# ---------------------------------------------------------------------------


def test_cadastro_service_clientes_crud_and_conflicts(db_session, usuarios):
    admin = usuarios["admin"]
    op = usuarios["operador"]
    cad = CadastroService(db_session)

    with pytest.raises(RegraNegocioError):
        cad.criar_cliente(op, nome="   ")

    c1 = cad.criar_cliente(op, nome="Carlos", documento="123.456.789-00", telefone="8199999")
    c2 = cad.criar_cliente(op, nome="Diana", documento="987.654.321-11")

    with pytest.raises(ConflitoError):
        cad.criar_cliente(op, nome="Duplicado", documento="123.456.789-00")

    # Atualizar cliente: sucesso (mantendo próprio documento), conflito, vazio e não encontrado
    atualizado = cad.atualizar_cliente(
        op,
        c1.id,
        nome="Carlos Silva",
        tipo_pessoa=TipoPessoa.PJ.value,
        documento="123.456.789-00",
        email="carlos@empresa.com",
        endereco="Rua A, 10",
        observacoes="VIP",
    )
    assert atualizado.nome == "Carlos Silva"
    assert atualizado.tipo_pessoa == TipoPessoa.PJ.value

    with pytest.raises(ConflitoError):
        cad.atualizar_cliente(
            op, c1.id, nome="Carlos", tipo_pessoa=TipoPessoa.PF.value, documento="987.654.321-11"
        )
    with pytest.raises(RegraNegocioError):
        cad.atualizar_cliente(op, c1.id, nome=" ", tipo_pessoa=TipoPessoa.PF.value)
    with pytest.raises(EntidadeNaoEncontradaError):
        cad.atualizar_cliente(op, 99999, nome="X", tipo_pessoa=TipoPessoa.PF.value)
    with pytest.raises(EntidadeNaoEncontradaError):
        cad.alterar_status_cliente(admin, 99999, False)


def test_cadastro_service_fornecedores_equipamentos_categorias_produtos_servicos(db_session, usuarios):
    admin = usuarios["admin"]
    op = usuarios["operador"]
    cad = CadastroService(db_session)

    # Fornecedores
    with pytest.raises(RegraNegocioError):
        cad.criar_fornecedor(op, razao_social="  ")
    with pytest.raises(RegraNegocioError):
        cad.criar_fornecedor(op, razao_social="F1", prazo_entrega_dias=-1)

    f1 = cad.criar_fornecedor(op, razao_social="Forn 1", cnpj="11.111.111/0001-11")
    f2 = cad.criar_fornecedor(op, razao_social="Forn 2", cnpj="22.222.222/0001-22")

    with pytest.raises(ConflitoError):
        cad.criar_fornecedor(op, razao_social="Forn Dup", cnpj="11.111.111/0001-11")

    cad.atualizar_fornecedor(
        op, f1.id, razao_social="Forn 1 Edit", nome_fantasia="F1", cnpj="11.111.111/0001-11", prazo_entrega_dias=5
    )
    assert f1.prazo_entrega_dias == 5

    with pytest.raises(EntidadeNaoEncontradaError):
        cad.atualizar_fornecedor(op, 99999, razao_social="X")
    with pytest.raises(RegraNegocioError):
        cad.atualizar_fornecedor(op, f1.id, razao_social="X", prazo_entrega_dias=-2)
    with pytest.raises(ConflitoError):
        cad.atualizar_fornecedor(op, f1.id, razao_social="X", cnpj="22.222.222/0001-22")

    cad.alterar_status_fornecedor(admin, f2.id, False)
    assert f2.ativo is False
    with pytest.raises(EntidadeNaoEncontradaError):
        cad.alterar_status_fornecedor(admin, 99999, False)

    # Equipamentos
    cli = cad.criar_cliente(op, nome="Cli Eq")
    with pytest.raises(EntidadeNaoEncontradaError):
        cad.criar_equipamento(op, cliente_id=99999, tipo="PC", marca="Dell", modelo="Opti")
    with pytest.raises(RegraNegocioError):
        cad.criar_equipamento(op, cliente_id=cli.id, tipo="", marca="Dell", modelo="Opti")

    eq = cad.criar_equipamento(op, cliente_id=cli.id, tipo="PC", marca="Dell", modelo="Opti")
    cad.alterar_status_equipamento(admin, eq.id, False)
    assert eq.ativo is False
    with pytest.raises(EntidadeNaoEncontradaError):
        cad.alterar_status_equipamento(admin, 99999, False)

    # Categorias
    with pytest.raises(RegraNegocioError):
        cad.criar_categoria(op, nome="  ")
    cat = cad.criar_categoria(op, nome="Placas")
    with pytest.raises(ConflitoError):
        cad.criar_categoria(op, nome="placas")

    # Produtos
    with pytest.raises(RegraNegocioError):
        cad.criar_produto(op, sku="", nome="P", categoria_id=cat.id)
    with pytest.raises(EntidadeNaoEncontradaError):
        cad.criar_produto(op, sku="P1", nome="P", categoria_id=99999)
    with pytest.raises(RegraNegocioError):
        cad.criar_produto(op, sku="P1", nome="P", categoria_id=cat.id, preco_custo=Decimal("-1"))
    with pytest.raises(RegraNegocioError):
        cad.criar_produto(op, sku="P1", nome="P", categoria_id=cat.id, estoque_minimo=-1)

    p1 = cad.criar_produto(op, sku="mb-01", nome="Placa Mãe", categoria_id=cat.id)
    with pytest.raises(ConflitoError):
        cad.criar_produto(op, sku="MB-01", nome="Dup", categoria_id=cat.id)

    cad.atualizar_produto(
        op,
        p1.id,
        nome="Placa Mãe ATX",
        categoria_id=cat.id,
        tipo=TipoProduto.PECA.value,
        unidade="pc",
        preco_custo=Decimal("200.00"),
        preco_venda=Decimal("350.00"),
        estoque_minimo=3,
        localizacao="B3",
    )
    assert p1.unidade == "PC" and p1.localizacao == "B3"
    with pytest.raises(EntidadeNaoEncontradaError):
        cad.atualizar_produto(
            op, 99999, nome="X", categoria_id=cat.id, tipo=TipoProduto.PECA.value,
            unidade="UN", preco_custo=Decimal("0"), preco_venda=Decimal("0"), estoque_minimo=0,
        )
    with pytest.raises(RegraNegocioError):
        cad.atualizar_produto(
            op, p1.id, nome="X", categoria_id=cat.id, tipo=TipoProduto.PECA.value,
            unidade="UN", preco_custo=Decimal("-1"), preco_venda=Decimal("0"), estoque_minimo=0,
        )
    cad.alterar_status_produto(admin, p1.id, False)
    assert p1.ativo is False
    with pytest.raises(EntidadeNaoEncontradaError):
        cad.alterar_status_produto(admin, 99999, False)

    # Serviços
    with pytest.raises(RegraNegocioError):
        cad.criar_servico(op, codigo="", nome="Limpeza")
    with pytest.raises(RegraNegocioError):
        cad.criar_servico(op, codigo="S1", nome="Limpeza", preco_padrao=Decimal("-5"))
    with pytest.raises(RegraNegocioError):
        cad.criar_servico(op, codigo="S1", nome="Limpeza", tempo_estimado_min=0)

    s1 = cad.criar_servico(op, codigo="srv-limp", nome="Limpeza Interna", preco_padrao=Decimal("80.00"))
    with pytest.raises(ConflitoError):
        cad.criar_servico(op, codigo="SRV-LIMP", nome="Dup")

    cad.atualizar_servico(
        op, s1.id, nome="Limpeza Completa", categoria="Preventiva", preco_padrao=Decimal("120.00"), tempo_estimado_min=90
    )
    assert s1.preco_padrao == Decimal("120.00")
    with pytest.raises(EntidadeNaoEncontradaError):
        cad.atualizar_servico(op, 99999, nome="X", categoria="H", preco_padrao=Decimal("0"), tempo_estimado_min=10)
    with pytest.raises(RegraNegocioError):
        cad.atualizar_servico(op, s1.id, nome="X", categoria="H", preco_padrao=Decimal("-1"), tempo_estimado_min=10)

    cad.alterar_status_servico(admin, s1.id, False)
    assert s1.ativo is False
    with pytest.raises(EntidadeNaoEncontradaError):
        cad.alterar_status_servico(admin, 99999, False)


# ---------------------------------------------------------------------------
# FinanceiroService
# ---------------------------------------------------------------------------


def test_financeiro_service_contas_titulos_manuais_estorno_e_resumo(db_session, usuarios):
    admin = usuarios["admin"]
    op = usuarios["operador"]
    fin = FinanceiroService(db_session)
    repo = FinanceiroRepository(db_session)
    contas = fin.garantir_contas_padrao()

    # criar_conta_financeira
    with pytest.raises(RegraNegocioError):
        fin.criar_conta_financeira(admin, nome="  ")
    c_nova = fin.criar_conta_financeira(
        admin, nome="Banco Digital", tipo=TipoContaFinanceira.BANCO.value, saldo_inicial=Decimal("500.00")
    )
    assert c_nova.nome == "Banco Digital"
    with pytest.raises(ConflitoError):
        fin.criar_conta_financeira(admin, nome="banco digital")

    # Validações gerar_titulos_parcelados
    with pytest.raises(RegraNegocioError):
        fin.criar_titulo_manual(
            op, tipo=TipoTituloFinanceiro.RECEBER, categoria="Venda", descricao="Zero",
            valor=Decimal("0.00"), data_vencimento=date.today(),
        )
    with pytest.raises(RegraNegocioError):
        fin.criar_titulo_manual(
            op, tipo=TipoTituloFinanceiro.RECEBER, categoria="Venda", descricao="ZeroP",
            valor=Decimal("100.00"), data_vencimento=date.today(), parcelas=0,
        )

    # Parcelamento com centavo de ajuste (100 / 3 = 33.33 + 33.33 + 33.34)
    hoje = date.today()
    titulos_3x = fin.criar_titulo_manual(
        op,
        tipo=TipoTituloFinanceiro.RECEBER,
        categoria="Contrato",
        descricao="Mensalidade",
        valor=Decimal("100.00"),
        data_vencimento=hoje - timedelta(days=5),  # 1ª parcela vencida!
        parcelas=3,
    )
    assert [t.valor_original for t in titulos_3x] == [Decimal("33.33"), Decimal("33.33"), Decimal("33.34")]

    # Título a pagar vencido
    t_pag = fin.criar_titulo_manual(
        op,
        tipo=TipoTituloFinanceiro.PAGAR,
        categoria="Energia",
        descricao="Conta de Luz",
        valor=Decimal("250.00"),
        data_vencimento=hoje - timedelta(days=2),
    )[0]

    # Validações de registrar_baixa
    with pytest.raises(EntidadeNaoEncontradaError):
        fin.registrar_baixa(op, titulo_id=99999, valor=Decimal("10"), conta_financeira_id=contas[0].id, forma_pagamento=FormaPagamento.PIX.value)
    with pytest.raises(EntidadeNaoEncontradaError):
        fin.registrar_baixa(op, titulo_id=t_pag.id, valor=Decimal("10"), conta_financeira_id=99999, forma_pagamento=FormaPagamento.PIX.value)
    with pytest.raises(RegraNegocioError):
        fin.registrar_baixa(op, titulo_id=t_pag.id, valor=Decimal("0"), conta_financeira_id=contas[0].id, forma_pagamento=FormaPagamento.PIX.value)
    with pytest.raises(RegraNegocioError):
        fin.registrar_baixa(op, titulo_id=t_pag.id, valor=Decimal("500"), conta_financeira_id=contas[0].id, forma_pagamento=FormaPagamento.PIX.value)

    # Baixa integral do título a receber 1 + descrição extra
    mov_rec = fin.registrar_baixa(
        op,
        titulo_id=titulos_3x[0].id,
        valor=Decimal("33.33"),
        conta_financeira_id=contas[0].id,
        forma_pagamento=FormaPagamento.PIX.value,
        descricao_extra="Comprovante #123",
    )
    assert "(Comprovante #123)" in mov_rec.descricao

    # Baixa em título já liquidado deve falhar
    with pytest.raises(RegraNegocioError):
        fin.registrar_baixa(
            op, titulo_id=titulos_3x[0].id, valor=Decimal("1"), conta_financeira_id=contas[0].id, forma_pagamento=FormaPagamento.PIX.value
        )

    # resumo_fluxo_caixa antes do estorno
    resumo = fin.resumo_fluxo_caixa()
    assert resumo["entradas_realizadas"] == Decimal("33.33")
    assert resumo["a_receber_previsto"] == Decimal("66.67")
    assert resumo["a_pagar_previsto"] == Decimal("250.00")
    assert resumo["titulos_vencidos"] == 1  # apenas t_pag está aberto e vencido
    assert resumo["saldo_projetado"] == resumo["saldo_atual"] + Decimal("66.67") - Decimal("250.00")

    # Estorno de título RECEBER já liquidado gera movimentação reversa SAIDA
    fin.cancelar_titulo(admin, titulo_id=titulos_3x[0].id, motivo="Estorno PIX")
    assert titulos_3x[0].status == StatusTituloFinanceiro.CANCELADO.value
    # Idempotente se cancelar de novo
    assert fin.cancelar_titulo(admin, titulo_id=titulos_3x[0].id).status == StatusTituloFinanceiro.CANCELADO.value
    with pytest.raises(EntidadeNaoEncontradaError):
        fin.cancelar_titulo(admin, titulo_id=99999)

    movs_estorno = repo.list_movimentacoes(tipo=TipoMovimentacaoFinanceira.SAIDA.value)
    assert any(m.categoria == "Estorno" and m.valor == Decimal("33.33") for m in movs_estorno)

    # Estorno de título PAGAR já pago gera movimentação reversa ENTRADA
    fin.registrar_baixa(
        op, titulo_id=t_pag.id, valor=Decimal("100.00"), conta_financeira_id=contas[1].id, forma_pagamento=FormaPagamento.TRANSFERENCIA.value
    )
    fin.cancelar_titulo(admin, titulo_id=t_pag.id, motivo="Estorno fornecedor")
    movs_entrada = repo.list_movimentacoes(tipo=TipoMovimentacaoFinanceira.ENTRADA.value)
    assert any(m.categoria == "Estorno" and m.valor == Decimal("100.00") for m in movs_entrada)

    # conciliar_movimentacao: not found + desconciliar
    with pytest.raises(EntidadeNaoEncontradaError):
        fin.conciliar_movimentacao(admin, mov_id=99999, conciliado=True)
    fin.conciliar_movimentacao(admin, mov_id=mov_rec.id, conciliado=True)
    assert mov_rec.conciliado is True and mov_rec.conciliado_por_id == admin.id
    fin.conciliar_movimentacao(admin, mov_id=mov_rec.id, conciliado=False)
    assert mov_rec.conciliado is False and mov_rec.conciliado_em is None


# ---------------------------------------------------------------------------
# OSService
# ---------------------------------------------------------------------------


def test_os_service_remover_peca_desconto_cancelamento_e_transicoes(db_session, usuarios):
    op = usuarios["operador"]
    cad = CadastroService(db_session)
    est = EstoqueService(db_session)
    os_svc = OSService(db_session)

    cli1 = cad.criar_cliente(op, nome="Cliente OS 1")
    cli2 = cad.criar_cliente(op, nome="Cliente OS 2")
    eq1 = cad.criar_equipamento(op, cliente_id=cli1.id, tipo="Notebook", marca="Dell", modelo="G15")
    eq2 = cad.criar_equipamento(op, cliente_id=cli2.id, tipo="PC", marca="Custom", modelo="Gamer")
    cat = cad.criar_categoria(op, nome="Componentes")
    peca = cad.criar_produto(op, sku="COOL-1", nome="Cooler", categoria_id=cat.id, preco_custo=Decimal("40.00"), preco_venda=Decimal("90.00"))
    est.ajustar_inventario(op, produto_id=peca.id, nova_quantidade=5, motivo="Inicial")
    srv = cad.criar_servico(op, codigo="SRV-TROCA", nome="Troca Cooler", preco_padrao=Decimal("60.00"))

    # Validações de abrir_os
    with pytest.raises(EntidadeNaoEncontradaError):
        os_svc.abrir_os(op, cliente_id=99999, equipamento_id=eq1.id, defeito_relatado="Teste")
    with pytest.raises(EntidadeNaoEncontradaError):
        os_svc.abrir_os(op, cliente_id=cli1.id, equipamento_id=99999, defeito_relatado="Teste")
    with pytest.raises(RegraNegocioError):
        os_svc.abrir_os(op, cliente_id=cli1.id, equipamento_id=eq2.id, defeito_relatado="Equip outro cli")
    with pytest.raises(RegraNegocioError):
        os_svc.abrir_os(op, cliente_id=cli1.id, equipamento_id=eq1.id, defeito_relatado="   ")

    os_obj = os_svc.abrir_os(op, cliente_id=cli1.id, equipamento_id=eq1.id, defeito_relatado="Superaquecimento")

    # Transições inválidas e bloqueio de FATURADA direto
    with pytest.raises(EntidadeNaoEncontradaError):
        os_svc.atualizar_status(op, os_id=99999, novo_status=StatusOS.EM_DIAGNOSTICO.value)
    with pytest.raises(RegraNegocioError):
        os_svc.atualizar_status(op, os_id=os_obj.id, novo_status=StatusOS.FATURADA.value)
    with pytest.raises(RegraNegocioError):
        os_svc.atualizar_status(op, os_id=os_obj.id, novo_status=StatusOS.CONCLUIDA.value)

    # Transição válida para EM_DIAGNOSTICO + atualização de diagnóstico sem mudar status
    os_svc.atualizar_status(
        op, os_id=os_obj.id, novo_status=StatusOS.EM_DIAGNOSTICO.value, diagnostico_tecnico="Cooler travado"
    )
    os_svc.atualizar_status(
        op, os_id=os_obj.id, novo_status=StatusOS.EM_DIAGNOSTICO.value, diagnostico_tecnico="Cooler queimado"
    )
    assert len(os_obj.historico) == 2

    # Validações adicionar_servico e adicionar_peca
    with pytest.raises(EntidadeNaoEncontradaError):
        os_svc.adicionar_servico(op, os_id=99999, servico_id=srv.id)
    with pytest.raises(EntidadeNaoEncontradaError):
        os_svc.adicionar_servico(op, os_id=os_obj.id, servico_id=99999)
    with pytest.raises(RegraNegocioError):
        os_svc.adicionar_servico(op, os_id=os_obj.id, servico_id=srv.id, quantidade=0)
    with pytest.raises(RegraNegocioError):
        os_svc.adicionar_servico(op, os_id=os_obj.id, servico_id=srv.id, valor_unitario=Decimal("-1"))

    with pytest.raises(EntidadeNaoEncontradaError):
        os_svc.adicionar_peca(op, os_id=99999, produto_id=peca.id)
    with pytest.raises(EntidadeNaoEncontradaError):
        os_svc.adicionar_peca(op, os_id=os_obj.id, produto_id=99999)
    with pytest.raises(RegraNegocioError):
        os_svc.adicionar_peca(op, os_id=os_obj.id, produto_id=peca.id, quantidade=0)

    os_svc.adicionar_servico(op, os_id=os_obj.id, servico_id=srv.id, quantidade=1)
    p_item1 = os_svc.adicionar_peca(op, os_id=os_obj.id, produto_id=peca.id, quantidade=2)
    p_item2 = os_svc.adicionar_peca(op, os_id=os_obj.id, produto_id=peca.id, quantidade=1)
    assert peca.estoque_atual == 2  # 5 - 2 - 1

    # remover_peca devolve 2 unidades ao estoque
    with pytest.raises(EntidadeNaoEncontradaError):
        os_svc.remover_peca(op, os_id=99999, os_peca_id=p_item1.id)
    with pytest.raises(EntidadeNaoEncontradaError):
        os_svc.remover_peca(op, os_id=os_obj.id, os_peca_id=99999)

    os_svc.remover_peca(op, os_id=os_obj.id, os_peca_id=p_item1.id)
    assert peca.estoque_atual == 4
    assert os_obj.valor_pecas == Decimal("90.00")

    # aplicar_desconto
    with pytest.raises(EntidadeNaoEncontradaError):
        os_svc.aplicar_desconto(op, os_id=99999, desconto=Decimal("10"))
    with pytest.raises(RegraNegocioError):
        os_svc.aplicar_desconto(op, os_id=os_obj.id, desconto=Decimal("-5"))
    with pytest.raises(RegraNegocioError):
        os_svc.aplicar_desconto(op, os_id=os_obj.id, desconto=Decimal("999.00"))

    os_svc.aplicar_desconto(op, os_id=os_obj.id, desconto=Decimal("20.00"))
    assert os_obj.valor_total == Decimal("130.00")  # 60 + 90 - 20

    # cancelar_os via atualizar_status(..., CANCELADA) devolve a peça restante (p_item2) ao estoque!
    os_svc.atualizar_status(op, os_id=os_obj.id, novo_status=StatusOS.CANCELADA.value, observacao="Cliente desistiu")
    assert os_obj.status == StatusOS.CANCELADA.value
    assert peca.estoque_atual == 5
    assert p_item2.baixado_estoque is False

    # Cancelar OS já cancelada é idempotente; editar OS cancelada falha
    assert os_svc.cancelar_os(op, os_id=os_obj.id).status == StatusOS.CANCELADA.value
    with pytest.raises(RegraNegocioError):
        os_svc.aplicar_desconto(op, os_id=os_obj.id, desconto=Decimal("0"))
    with pytest.raises(EntidadeNaoEncontradaError):
        os_svc.cancelar_os(op, os_id=99999)


# ---------------------------------------------------------------------------
# EstoqueService, CompraService, VendaService e ComprovanteService
# ---------------------------------------------------------------------------


def test_estoque_compra_venda_and_comprovante_edge_cases(db_session, usuarios):
    admin = usuarios["admin"]
    op = usuarios["operador"]
    cad = CadastroService(db_session)
    est = EstoqueService(db_session)
    cmp_svc = CompraService(db_session)
    os_svc = OSService(db_session)
    vnd_svc = VendaService(db_session)

    cli = cad.criar_cliente(op, nome="Cliente Venda", documento="555.444.333-22", telefone="81977776666")
    eq = cad.criar_equipamento(op, cliente_id=cli.id, tipo="Monitor", marca="LG", modelo="24MK")
    forn = cad.criar_fornecedor(op, razao_social="Fornecedor Edge")
    cat = cad.criar_categoria(op, nome="Cabos")
    prod = cad.criar_produto(op, sku="HDMI-2M", nome="Cabo HDMI", categoria_id=cat.id, preco_custo=Decimal("10"), preco_venda=Decimal("30"))
    srv = cad.criar_servico(op, codigo="SRV-MON", nome="Reparo Fonte Monitor", preco_padrao=Decimal("150"))

    # EstoqueService edge cases
    with pytest.raises(RegraNegocioError):
        est.registrar_entrada(op, produto_id=prod.id, quantidade=0, tipo=TipoMovimentacaoEstoque.AJUSTE_ENTRADA, origem_modulo=OrigemModulo.ESTOQUE)
    with pytest.raises(EntidadeNaoEncontradaError):
        est.registrar_entrada(op, produto_id=99999, quantidade=1, tipo=TipoMovimentacaoEstoque.AJUSTE_ENTRADA, origem_modulo=OrigemModulo.ESTOQUE)
    with pytest.raises(RegraNegocioError):
        est.registrar_saida(op, produto_id=prod.id, quantidade=0, tipo=TipoMovimentacaoEstoque.AJUSTE_SAIDA, origem_modulo=OrigemModulo.ESTOQUE)
    with pytest.raises(EntidadeNaoEncontradaError):
        est.registrar_saida(op, produto_id=99999, quantidade=1, tipo=TipoMovimentacaoEstoque.AJUSTE_SAIDA, origem_modulo=OrigemModulo.ESTOQUE)

    with pytest.raises(RegraNegocioError):
        est.ajustar_inventario(op, produto_id=prod.id, nova_quantidade=-1, motivo="Erro")
    with pytest.raises(RegraNegocioError):
        est.ajustar_inventario(op, produto_id=prod.id, nova_quantidade=5, motivo="  ")
    with pytest.raises(EntidadeNaoEncontradaError):
        est.ajustar_inventario(op, produto_id=99999, nova_quantidade=5, motivo="Ok")

    assert est.ajustar_inventario(op, produto_id=prod.id, nova_quantidade=0, motivo="Igual") is None
    est.ajustar_inventario(op, produto_id=prod.id, nova_quantidade=10, motivo="Entrada")
    mov_saida = est.ajustar_inventario(op, produto_id=prod.id, nova_quantidade=7, motivo="Quebra")
    assert mov_saida.tipo == TipoMovimentacaoEstoque.AJUSTE_SAIDA.value
    assert prod.estoque_atual == 7

    # CompraService edge cases
    with pytest.raises(EntidadeNaoEncontradaError):
        cmp_svc.criar_compra(op, fornecedor_id=99999, itens=[{"produto_id": prod.id, "quantidade": 1, "custo_unitario": 10}])
    with pytest.raises(RegraNegocioError):
        cmp_svc.criar_compra(op, fornecedor_id=forn.id, itens=[])
    with pytest.raises(RegraNegocioError):
        cmp_svc.criar_compra(op, fornecedor_id=forn.id, itens=[{"produto_id": prod.id, "quantidade": 1, "custo_unitario": 10}], parcelas=0)
    with pytest.raises(EntidadeNaoEncontradaError):
        cmp_svc.criar_compra(op, fornecedor_id=forn.id, itens=[{"produto_id": 99999, "quantidade": 1, "custo_unitario": 10}])
    with pytest.raises(RegraNegocioError):
        cmp_svc.criar_compra(op, fornecedor_id=forn.id, itens=[{"produto_id": prod.id, "quantidade": 0, "custo_unitario": 10}])

    c_rasc = cmp_svc.criar_compra(op, fornecedor_id=forn.id, itens=[{"produto_id": prod.id, "quantidade": 2, "custo_unitario": 12}], receber_agora=False)
    cmp_svc.cancelar_compra(op, compra_id=c_rasc.id)
    assert c_rasc.status == StatusCompra.CANCELADA.value
    assert cmp_svc.cancelar_compra(op, compra_id=c_rasc.id).status == StatusCompra.CANCELADA.value

    with pytest.raises(EntidadeNaoEncontradaError):
        cmp_svc.receber_compra(op, compra_id=99999)
    with pytest.raises(RegraNegocioError):
        cmp_svc.receber_compra(op, compra_id=c_rasc.id)
    with pytest.raises(EntidadeNaoEncontradaError):
        cmp_svc.cancelar_compra(op, compra_id=99999)

    # VendaService edge cases
    with pytest.raises(EntidadeNaoEncontradaError):
        vnd_svc.criar_venda_direta(op, cliente_id=99999, itens=[{"produto_id": prod.id, "quantidade": 1}])
    with pytest.raises(RegraNegocioError):
        vnd_svc.criar_venda_direta(op, cliente_id=cli.id, itens=[])
    with pytest.raises(RegraNegocioError):
        vnd_svc.criar_venda_direta(op, cliente_id=cli.id, itens=[{"produto_id": prod.id, "quantidade": 1}], parcelas=0)
    with pytest.raises(EntidadeNaoEncontradaError):
        vnd_svc.criar_venda_direta(op, cliente_id=cli.id, itens=[{"produto_id": 99999, "quantidade": 1}])
    with pytest.raises(RegraNegocioError):
        vnd_svc.criar_venda_direta(op, cliente_id=cli.id, itens=[{"produto_id": prod.id, "quantidade": 0}])
    with pytest.raises(RegraNegocioError):
        vnd_svc.criar_venda_direta(op, cliente_id=cli.id, itens=[{"produto_id": prod.id, "quantidade": 1}], desconto=Decimal("999"))

    orc = vnd_svc.criar_venda_direta(
        op, cliente_id=cli.id, itens=[{"produto_id": prod.id, "quantidade": 1}], observacoes="Orçamento rápido", faturar_agora=False
    )
    # PDF de orçamento com documento, telefone e observações
    assert gerar_pdf_venda(orc).startswith(b"%PDF-")

    vnd_svc.cancelar_venda(op, venda_id=orc.id)
    assert orc.status == StatusVenda.CANCELADA.value
    assert vnd_svc.cancelar_venda(op, venda_id=orc.id).status == StatusVenda.CANCELADA.value

    with pytest.raises(EntidadeNaoEncontradaError):
        vnd_svc.faturar_venda(op, venda_id=99999)
    with pytest.raises(RegraNegocioError):
        vnd_svc.faturar_venda(op, venda_id=orc.id)
    with pytest.raises(EntidadeNaoEncontradaError):
        vnd_svc.cancelar_venda(op, venda_id=99999)

    # Criar venda direta já faturada
    v_dir = vnd_svc.criar_venda_direta(
        op, cliente_id=cli.id, itens=[{"produto_id": prod.id, "quantidade": 1}], faturar_agora=True
    )
    assert v_dir.status == StatusVenda.FATURADA.value

    # Faturar OS: validações + cancelar venda de OS reverte OS para CONCLUIDA
    os_vazia = os_svc.abrir_os(op, cliente_id=cli.id, equipamento_id=eq.id, defeito_relatado="Sem imagem")
    with pytest.raises(EntidadeNaoEncontradaError):
        vnd_svc.faturar_ordem_servico(op, os_id=99999)
    with pytest.raises(RegraNegocioError):
        vnd_svc.faturar_ordem_servico(op, os_id=os_vazia.id)

    os_svc.atualizar_status(op, os_id=os_vazia.id, novo_status=StatusOS.EM_DIAGNOSTICO.value, diagnostico_tecnico="Capacitor estufado")
    os_svc.atualizar_status(op, os_id=os_vazia.id, novo_status=StatusOS.CONCLUIDA.value, solucao_aplicada="Troca de capacitor")
    with pytest.raises(RegraNegocioError):
        vnd_svc.faturar_ordem_servico(op, os_id=os_vazia.id)  # sem itens

    os_svc.atualizar_status(op, os_id=os_vazia.id, novo_status=StatusOS.EM_EXECUCAO.value)
    os_svc.adicionar_servico(op, os_id=os_vazia.id, servico_id=srv.id)
    os_svc.atualizar_status(op, os_id=os_vazia.id, novo_status=StatusOS.CONCLUIDA.value)
    assert gerar_pdf_os(os_vazia).startswith(b"%PDF-")

    venda_os = vnd_svc.faturar_ordem_servico(op, os_id=os_vazia.id)
    assert os_vazia.status == StatusOS.FATURADA.value
    with pytest.raises(RegraNegocioError):
        os_svc.cancelar_os(op, os_id=os_vazia.id)

    # Cancelar venda vinculada à OS volta a OS para CONCLUIDA
    vnd_svc.cancelar_venda(admin, venda_id=venda_os.id, motivo="Reemissão")
    assert venda_os.status == StatusVenda.CANCELADA.value
    assert os_vazia.status == StatusOS.CONCLUIDA.value

    # _safe helper com None e caracteres especiais
    assert _safe(None) == "-"
    assert _safe("A—B “C” • 🚀") == 'A-B "C" * ?'
