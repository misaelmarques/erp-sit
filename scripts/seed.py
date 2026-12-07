"""Script de seed operacional do TechFix ERP.

Popula ~5 meses de histórico realista executando operações reais pelos próprios Services
(Cadastros → Compras → Estoque → OS → Vendas → Financeiro), garantindo 100% de
integridade entre módulos para demonstração da 1ª VA e análises da 2ª VA.

Uso:
    python -m scripts.seed
"""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from src.auth.permissions import sync_authenticated_user
from src.db.session import get_session, init_db
from src.models.base import (
    FormaPagamento,
    PerfilUsuario,
    PrioridadeOS,
    StatusOS,
    StatusTituloFinanceiro,
    TipoPessoa,
    TipoProduto,
    TipoTituloFinanceiro,
)
from src.repositories.cadastro_repo import CadastroRepository
from src.repositories.financeiro_repo import FinanceiroRepository
from src.services.cadastro_service import CadastroService
from src.services.compra_service import CompraService
from src.services.financeiro_service import FinanceiroService
from src.services.os_service import OSService
from src.services.venda_service import VendaService


def run_seed() -> None:
    rng = random.Random(2026)
    init_db()

    with get_session() as session:
        cad_repo = CadastroRepository(session)
        if cad_repo.list_produtos(only_active=False):
            print("Banco já contém produtos cadastrados. Seed ignorado para evitar duplicação.")
            return

        # 1. Usuários (Admin + Técnico/Operador + Visualizador)
        admin = sync_authenticated_user(
            session,
            email="admin@techfix.local",
            nome="Misael (Admin)",
            forced_perfil=PerfilUsuario.ADMIN.value,
        )
        tecnico = sync_authenticated_user(
            session,
            email="tecnico@techfix.local",
            nome="Lucas Técnico",
            forced_perfil=PerfilUsuario.OPERADOR.value,
        )
        sync_authenticated_user(
            session,
            email="auditor@techfix.local",
            nome="Marina Auditoria",
            forced_perfil=PerfilUsuario.VISUALIZADOR.value,
        )

        cad = CadastroService(session)
        fin = FinanceiroService(session)
        cmp_svc = CompraService(session)
        os_svc = OSService(session)
        vnd_svc = VendaService(session)

        contas = fin.garantir_contas_padrao()
        conta_caixa, conta_banco = contas[0], contas[1]

        # 2. Categorias
        cat_ssd = cad.criar_categoria(admin, nome="Armazenamento (SSD/HD)", descricao="SSDs NVMe, SATA e HDs")
        cat_ram = cad.criar_categoria(admin, nome="Memória RAM", descricao="DDR4 e DDR5 para notebooks/PCs")
        cat_tela = cad.criar_categoria(admin, nome="Telas e Displays", descricao="Telas LCD/IPS/OLED")
        cat_bat = cad.criar_categoria(admin, nome="Baterias e Fontes", descricao="Baterias internas e carregadores")
        cat_acess = cad.criar_categoria(admin, nome="Acessórios e Periféricos", descricao="Cabos, mouses, pastas térmicas")

        # 3. Fornecedores
        forn1 = cad.criar_fornecedor(
            admin,
            razao_social="Nordeste Distribuidora de Informática LTDA",
            nome_fantasia="Nordeste Tech",
            cnpj="12.345.678/0001-90",
            telefone="(81) 3344-5500",
            email="vendas@nordestetech.com.br",
            prazo_entrega_dias=3,
        )
        forn2 = cad.criar_fornecedor(
            admin,
            razao_social="Agreste Peças e Componentes Eletrônicos ME",
            nome_fantasia="Agreste Parts",
            cnpj="23.456.789/0001-11",
            telefone="(87) 3761-2211",
            email="contato@agresteparts.com.br",
            prazo_entrega_dias=2,
        )

        # 4. Produtos
        produtos_spec = [
            ("SSD-480-SATA", "SSD 480GB SATA III", cat_ssd.id, TipoProduto.PECA.value, Decimal("165.00"), Decimal("289.00"), 3, "Prat. A1"),
            ("SSD-1TB-NVME", "SSD 1TB NVMe M.2", cat_ssd.id, TipoProduto.PECA.value, Decimal("295.00"), Decimal("489.00"), 2, "Prat. A2"),
            ("RAM-8G-DDR4", "Memória RAM 8GB DDR4 Notebook", cat_ram.id, TipoProduto.PECA.value, Decimal("110.00"), Decimal("210.00"), 4, "Prat. B1"),
            ("RAM-16G-DDR4", "Memória RAM 16GB DDR4 Notebook", cat_ram.id, TipoProduto.PECA.value, Decimal("205.00"), Decimal("369.00"), 2, "Prat. B2"),
            ("TELA-156-FHD", "Tela 15.6\" Full HD IPS 30 Pinos", cat_tela.id, TipoProduto.PECA.value, Decimal("320.00"), Decimal("590.00"), 2, "Armário C1"),
            ("BAT-DELL-3C", "Bateria Notebook Dell 3 Células", cat_bat.id, TipoProduto.PECA.value, Decimal("145.00"), Decimal("280.00"), 2, "Prat. D1"),
            ("FNT-65W-USBC", "Carregador Universal USB-C 65W", cat_bat.id, TipoProduto.ACESSORIO.value, Decimal("78.00"), Decimal("159.00"), 3, "Vitrine V1"),
            ("PST-TERM-5G", "Pasta Térmica Prata 5g", cat_acess.id, TipoProduto.INSUMO.value, Decimal("18.00"), Decimal("45.00"), 5, "Bancada 1"),
            ("MSE-BT-PRO", "Mouse Sem Fio Bluetooth Ergonomic", cat_acess.id, TipoProduto.ACESSORIO.value, Decimal("48.00"), Decimal("109.00"), 4, "Vitrine V2"),
        ]
        produtos = [
            cad.criar_produto(
                admin,
                sku=sku,
                nome=nome,
                categoria_id=cat_id,
                tipo=tipo,
                preco_custo=custo,
                preco_venda=venda,
                estoque_minimo=est_min,
                localizacao=loc,
            )
            for sku, nome, cat_id, tipo, custo, venda, est_min, loc in produtos_spec
        ]

        # 5. Serviços Técnicos
        servicos = [
            cad.criar_servico(admin, codigo="SRV-DIAG", nome="Diagnóstico Técnico Avançado", categoria="Diagnóstico", preco_padrao=Decimal("60.00"), tempo_estimado_min=45),
            cad.criar_servico(admin, codigo="SRV-FORM", nome="Formatação + Backup + Drivers", categoria="Software", preco_padrao=Decimal("140.00"), tempo_estimado_min=90),
            cad.criar_servico(admin, codigo="SRV-LIMP", nome="Limpeza Interna + Troca Pasta Térmica", categoria="Limpeza", preco_padrao=Decimal("120.00"), tempo_estimado_min=60),
            cad.criar_servico(admin, codigo="SRV-UPGR", nome="Instalação de SSD/RAM + Clonagem", categoria="Hardware", preco_padrao=Decimal("110.00"), tempo_estimado_min=60),
            cad.criar_servico(admin, codigo="SRV-TELA", nome="Substituição de Tela de Notebook", categoria="Hardware", preco_padrao=Decimal("180.00"), tempo_estimado_min=90),
            cad.criar_servico(admin, codigo="SRV-PLAC", nome="Reparo em Placa-Mãe (Microsoldagem)", categoria="Microsoldagem", preco_padrao=Decimal("320.00"), tempo_estimado_min=180),
        ]

        # 6. Clientes e Equipamentos
        clientes_data = [
            ("Ana Paula Ferreira", TipoPessoa.PF.value, "111.222.333-44", "(87) 99911-1001", "Notebook", "Dell", "Inspiron 15 3520"),
            ("Carlos Eduardo Lima", TipoPessoa.PF.value, "222.333.444-55", "(87) 99911-1002", "Notebook", "Lenovo", "IdeaPad 3i"),
            ("Clínica Saúde Agreste LTDA", TipoPessoa.PJ.value, "33.444.555/0001-22", "(87) 3762-9000", "Desktop", "HP", "ProDesk 400 G7"),
            ("Mariana Costa Santos", TipoPessoa.PF.value, "444.555.666-77", "(87) 99911-1004", "Notebook", "Acer", "Aspire 5"),
            ("Rafael Oliveira Souza", TipoPessoa.PF.value, "555.666.777-88", "(87) 99911-1005", "Notebook", "Apple", "MacBook Air M1"),
            ("Escritório Contábil Garanhuns", TipoPessoa.PJ.value, "44.555.666/0001-88", "(87) 3761-4400", "Desktop", "Dell", "OptiPlex 3090"),
        ]
        clientes = []
        equipamentos = []
        for idx, (nome, tp, doc, tel, eq_tipo, marca, modelo) in enumerate(clientes_data, start=1):
            c = cad.criar_cliente(admin, nome=nome, tipo_pessoa=tp, documento=doc, telefone=tel)
            e = cad.criar_equipamento(
                admin,
                cliente_id=c.id,
                tipo=eq_tipo,
                marca=marca,
                modelo=modelo,
                numero_serie=f"SN-TFX-{202600 + idx}",
                acessorios_padrao="Fonte/Carregador",
            )
            clientes.append(c)
            equipamentos.append(e)

        hoje = date.today()
        agora = datetime.now(timezone.utc)

        # 7. Compras distribuídas nos últimos 5 meses (abastece estoque + contas a pagar)
        for mes_offset in [140, 105, 70, 35, 10]:
            dt_cmp = hoje - timedelta(days=mes_offset)
            dt_rec = datetime(dt_cmp.year, dt_cmp.month, dt_cmp.day, 10, 30, tzinfo=timezone.utc)
            itens_cmp = [
                {
                    "produto_id": p.id,
                    "quantidade": rng.randint(4, 8),
                    "custo_unitario": p.preco_custo,
                }
                for p in produtos
            ]
            cmp_svc.criar_compra(
                admin,
                fornecedor_id=forn1.id if mes_offset % 2 == 0 else forn2.id,
                itens=itens_cmp,
                forma_pagamento=FormaPagamento.BOLETO.value,
                parcelas=2,
                data_compra=dt_cmp,
                observacoes=f"Reposição programada ({dt_cmp.strftime('%m/%Y')})",
                receber_agora=True,
                primeiro_vencimento=dt_cmp + timedelta(days=20),
                data_recebimento=dt_rec,
            )

        # 8. Despesas fixas mensais (Aluguel, Energia, Internet) nos últimos 4 meses
        for m in range(4, 0, -1):
            dt_desp = hoje - timedelta(days=30 * m)
            for cat_d, desc_d, val_d in [
                ("Aluguel", f"Aluguel da loja ({dt_desp.strftime('%m/%Y')})", Decimal("1800.00")),
                ("Energia e Água", f"Energia elétrica ({dt_desp.strftime('%m/%Y')})", Decimal("420.00")),
                ("Internet e Telefonia", f"Link fibra empresarial ({dt_desp.strftime('%m/%Y')})", Decimal("189.90")),
            ]:
                fin.criar_titulo_manual(
                    admin,
                    tipo=TipoTituloFinanceiro.PAGAR,
                    categoria=cat_d,
                    descricao=desc_d,
                    valor=val_d,
                    data_vencimento=dt_desp + timedelta(days=5),
                    data_emissao=dt_desp,
                )

        # 9. Ordens de Serviço ao longo dos últimos 120 dias (faturadas + em andamento)
        defeitos = [
            "Equipamento muito lento ao iniciar o sistema operacional.",
            "Tela trincada após queda acidental, sem imagem na metade direita.",
            "Superaquecimento e desligamento súbito após 20 minutos de uso.",
            "Bateria não segura carga fora da tomada.",
            "Não liga ao pressionar o botão power.",
        ]
        formas = [
            FormaPagamento.PIX.value,
            FormaPagamento.CARTAO_CREDITO.value,
            FormaPagamento.CARTAO_DEBITO.value,
            FormaPagamento.DINHEIRO.value,
        ]
        for i in range(18):
            dias_atras = 120 - (i * 6)
            dt_ab = agora - timedelta(days=dias_atras, hours=rng.randint(1, 5))
            cli_idx = i % len(clientes)
            os_obj = os_svc.abrir_os(
                tecnico,
                cliente_id=clientes[cli_idx].id,
                equipamento_id=equipamentos[cli_idx].id,
                defeito_relatado=defeitos[i % len(defeitos)],
                prioridade=rng.choice([PrioridadeOS.NORMAL.value, PrioridadeOS.ALTA.value, PrioridadeOS.URGENTE.value]),
                tecnico_id=tecnico.id,
                aberta_em=dt_ab,
            )
            os_svc.atualizar_status(
                tecnico,
                os_id=os_obj.id,
                novo_status=StatusOS.EM_DIAGNOSTICO.value,
                diagnostico_tecnico="Avaliação de bancada concluída.",
                timestamp=dt_ab + timedelta(hours=3),
            )
            os_svc.adicionar_servico(
                tecnico,
                os_id=os_obj.id,
                servico_id=servicos[i % len(servicos)].id,
            )
            # Aplica 1 peça em ~75% das OS
            if i % 4 != 0:
                peca = produtos[i % 6]
                os_svc.adicionar_peca(
                    tecnico,
                    os_id=os_obj.id,
                    produto_id=peca.id,
                    quantidade=1,
                    timestamp=dt_ab + timedelta(hours=6),
                )

            if i < 15:
                os_svc.atualizar_status(
                    tecnico,
                    os_id=os_obj.id,
                    novo_status=StatusOS.EM_EXECUCAO.value,
                    timestamp=dt_ab + timedelta(hours=8),
                )
                os_svc.atualizar_status(
                    tecnico,
                    os_id=os_obj.id,
                    novo_status=StatusOS.CONCLUIDA.value,
                    solucao_aplicada="Reparo efetuado e testes de estresse aprovados.",
                    timestamp=dt_ab + timedelta(days=rng.randint(1, 3)),
                )
                forma = rng.choice(formas)
                parcelas = 2 if forma == FormaPagamento.CARTAO_CREDITO.value else 1
                vnd_svc.faturar_ordem_servico(
                    tecnico,
                    os_id=os_obj.id,
                    forma_pagamento=forma,
                    parcelas=parcelas,
                    liquidar_agora=(parcelas == 1),
                    conta_financeira_id=conta_banco.id if forma != FormaPagamento.DINHEIRO.value else conta_caixa.id,
                    primeiro_vencimento=(dt_ab + timedelta(days=2)).date(),
                    data_faturamento=dt_ab + timedelta(days=2),
                )
            elif i == 15:
                os_svc.atualizar_status(
                    tecnico,
                    os_id=os_obj.id,
                    novo_status=StatusOS.CONCLUIDA.value,
                    solucao_aplicada="Pronto para retirada e faturamento.",
                    timestamp=agora - timedelta(hours=4),
                )
            else:
                os_svc.atualizar_status(
                    tecnico,
                    os_id=os_obj.id,
                    novo_status=StatusOS.EM_EXECUCAO.value,
                    timestamp=agora - timedelta(hours=2),
                )

        # 10. Vendas diretas de balcão (peças e acessórios) + 2 orçamentos em aberto
        for j in range(14):
            dias_atras = 115 - (j * 8)
            dt_v = agora - timedelta(days=dias_atras)
            prod = produtos[rng.choice([0, 1, 2, 6, 8])]
            forma = rng.choice(formas)
            parcelas = 2 if forma == FormaPagamento.CARTAO_CREDITO.value else 1
            vnd_svc.criar_venda_direta(
                tecnico,
                cliente_id=clientes[j % len(clientes)].id,
                itens=[{"produto_id": prod.id, "quantidade": rng.randint(1, 2)}],
                desconto=Decimal("10.00") if j % 3 == 0 else Decimal("0.00"),
                forma_pagamento=forma,
                parcelas=parcelas,
                faturar_agora=(j < 12),
                liquidar_agora=(j < 12 and parcelas == 1),
                conta_financeira_id=conta_banco.id if forma != FormaPagamento.DINHEIRO.value else conta_caixa.id,
                primeiro_vencimento=dt_v.date(),
                data_faturamento=dt_v,
            )

        # 11. Liquidação de títulos vencidos antigos (para fluxo de caixa realista) e conciliação
        fin_repo = FinanceiroRepository(session)
        for t in fin_repo.list_titulos(limit=500):
            if (
                t.status == StatusTituloFinanceiro.ABERTO.value
                and t.data_vencimento <= hoje - timedelta(days=5)
            ):
                fin.registrar_baixa(
                    admin,
                    titulo_id=t.id,
                    valor=t.valor_em_aberto,
                    conta_financeira_id=conta_banco.id,
                    forma_pagamento=FormaPagamento.TRANSFERENCIA.value,
                    data_movimentacao=datetime(
                        t.data_vencimento.year,
                        t.data_vencimento.month,
                        t.data_vencimento.day,
                        15,
                        0,
                        tzinfo=timezone.utc,
                    ),
                )

        for idx_m, m in enumerate(fin_repo.list_movimentacoes(limit=500)):
            if idx_m % 2 == 0:
                fin.conciliar_movimentacao(admin, mov_id=m.id, conciliado=True)

    print("Seed operacional concluído com sucesso! Histórico de 5 meses populado via Services.")


if __name__ == "__main__":
    run_seed()
