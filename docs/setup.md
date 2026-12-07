# Guia de Setup — TechFix ERP (Supabase, Google OAuth e Streamlit Cloud)

Este guia cobre a configuração local e a publicação no **Streamlit Community Cloud** conforme a Seção 4.1 do edital.

---

## 1. Ambiente Local (Desenvolvimento)

```powershell
# 1. Criar e ativar o ambiente virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependências
pip install -r requirements.txt pytest

# 3. Copiar variáveis de ambiente de exemplo (opcional para modo dev rápido com SQLite)
Copy-Item .env.example .env

# 4. Aplicar migrações do banco de dados
alembic upgrade head

# 5. (Opcional) Popular histórico operacional realista para testes e 2ª VA
python -m scripts.seed

# 6. Executar o sistema
streamlit run app.py
```

---

## 2. Configurar PostgreSQL no Supabase

1. Acesse [supabase.com](https://supabase.com), crie um novo projeto (região recomendada: **South America / São Paulo**).
2. No painel do projeto, clique em **Connect** (topo) → aba **Session Pooler** (recomendado para compatibilidade IPv4 no Streamlit Community Cloud).
3. Copie a string de conexão PostgreSQL e substitua `[YOUR-PASSWORD]` pela senha do banco:
   ```text
   postgresql+psycopg://postgres.<PROJECT_REF>:<SENHA>@aws-0-sa-east-1.pooler.supabase.com:5432/postgres?sslmode=require
   ```
4. Coloque essa URL em `.env` (`DATABASE_URL=...`) ou em `.streamlit/secrets.toml` (`[database].url`) e rode:
   ```powershell
   alembic upgrade head
   ```
   Isso criará todas as 16 tabelas, chaves estrangeiras, índices e restrições no seu PostgreSQL do Supabase.

---

## 3. Configurar Login com Google (Google Cloud Console)

O sistema usa o OIDC nativo do Streamlit (`st.login()`).

1. Acesse [console.cloud.google.com](https://console.cloud.google.com) e crie um projeto (ex: `techfix-erp`).
2. Vá em **APIs e Serviços → Tela de permissão OAuth (Google Auth Platform)**:
   - Tipo de usuário: **Externo** (para permitir sua conta Google e a conta institucional do professor).
   - Preencha nome do app e e-mail de suporte.
   - Em **Público-alvo / Usuários de teste**, adicione seu e-mail e o do professor (ou publique o app em produção para qualquer conta Google).
3. Vá em **Clientes → Criar cliente OAuth → Aplicativo da Web**:
   - Em **URIs de redirecionamento autorizados**, adicione:
     - Local: `http://localhost:8501/oauth2callback`
     - Produção (Streamlit Cloud): `https://<nome-do-seu-app>.streamlit.app/oauth2callback`
4. Copie o **Client ID** e o **Client Secret**.
5. Copie `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml` e preencha:
   - `[database].url`
   - `[app].admin_emails` (coloque seu e-mail e, se desejar, o do professor)
   - `[app].dev_auth_bypass = false`
   - `[auth].redirect_uri`, `[auth].cookie_secret`, `[auth.google].client_id` e `[auth.google].client_secret`.

---

## 4. Publicar no Streamlit Community Cloud

1. Faça push do repositório para o **GitHub** (verifique que `.env` e `.streamlit/secrets.toml` NÃO foram enviados — já estão no `.gitignore`).
2. Acesse [share.streamlit.io](https://share.streamlit.io) → **Create app** → selecione o repositório, branch `main` e arquivo principal `app.py`.
3. Em **Advanced settings → Secrets**, cole o conteúdo do seu `.streamlit/secrets.toml`, atualizando:
   - `redirect_uri = "https://<seu-app>.streamlit.app/oauth2callback"`
   - `dev_auth_bypass = false`
4. Clique em **Deploy**. O sistema estará acessível via URL pública com login Google + PostgreSQL no Supabase.
