# 🗄️ Text2SQL

Converte perguntas em linguagem natural (**português ou inglês**) para queries SQL usando Gemini e busca semântica com embeddings.

## 🏗️ Arquitetura

```
Usuário (Streamlit)
       ↓  pergunta em texto
   FastAPI Backend
       ↓
    EmbeddingService          ← text-embedding-004
  (Busca Semântica)         ← encontra tabelas relevantes
       ↓
    LLMService (Gemini)      ← gemini-2.0-flash
   (Gera o SQL)
       ↓
  Retorna SQL + Explicação
```

## 📁 Estrutura do Projeto

```
Text2SQL/
├── backend/
│   ├── __init__.py         # Torna backend um pacote Python
│   ├── main.py             # FastAPI - endpoints e configuração
│   ├── schema.py           # Modelos Pydantic (validação de dados)
│   ├── embeddings.py       # Serviço de embeddings (text-embedding-004)
│   ├── llm.py              # Serviço LLM (Gemini - geração do SQL)
│   └── database_schemas.py # Definições DDL das tabelas disponíveis
├── frontend/
│   └── app.py              # Interface Streamlit
├── .env.example            # Template das variáveis de ambiente
├── .gitignore
├── requirements.txt
└── README.md
```

## 🚀 Como Executar

### 1. Pré-requisitos
- Python 3.11+
- Conta Google AI Studio com API key: https://aistudio.google.com

### 2. Instalar dependências
```bash
pip install -r requirements.txt
```

### 3. Configurar variáveis de ambiente
```bash
# Windows
copy .env.example .env

# Linux/Mac
cp .env.example .env
```
Abra o `.env` e adicione sua chave do Google AI Studio:
```
GOOGLE_API_KEY=sua-chave-aqui
```

### 4. Iniciar o backend (FastAPI)
```bash
# Execute da raiz do projeto
uvicorn backend.main:app --reload --port 8000
```
- API disponível em: http://localhost:8000
- Documentação Swagger: http://localhost:8000/docs

### 5. Iniciar o frontend (Streamlit)
```bash
# Em outro terminal
streamlit run frontend/app.py
```
- Interface disponível em: http://localhost:8501

## 💡 Exemplos de Perguntas

| Português | Inglês |
|-----------|--------|
| Quais clientes fizeram mais de 5 pedidos? | Which customers placed more than 5 orders? |
| Qual o produto mais vendido em 2024? | What is the best-selling product in 2024? |
| Mostre o faturamento mensal do último ano | Show monthly revenue for the last year |
| Quais funcionários têm salário acima de R$5000? | Which employees earn more than R$5000? |

## 🧠 Como Funciona (para aprendizado)

### 1. Embeddings (text-embedding-004)
- Um **embedding** é a conversão de texto em um vetor numérico
- Textos semanticamente similares têm vetores próximos no espaço
- Usamos para encontrar quais tabelas são relevantes para a pergunta

### 2. Similaridade Cosseno
- Mede a proximidade entre dois vetores
- Resultado entre -1 e 1 (1 = idêntico, 0 = sem relação)

### 3. Gemini (gemini-2.0-flash)
- Recebe a pergunta + schemas das tabelas relevantes
- Gera a query SQL com explicação em português
- Retorna JSON estruturado

### 4. FastAPI
- Framework para criar APIs REST em Python
- Validação automática com Pydantic
- Documentação automática com Swagger

### 5. Streamlit
- Converte código Python em interface web
- Ideal para protótipos e ferramentas internas

## 📝 Adicionando Novas Tabelas

Edite `backend/database_schemas.py` e adicione um novo item à lista `DATABASE_SCHEMAS`:

```python
{
    "name": "minha_tabela",
    "description": "Descrição da tabela para busca semântica",
    "ddl": """
CREATE TABLE minha_tabela (
    id    INT PRIMARY KEY,
    nome  VARCHAR(100)
);"""
}
```

Reinicie o backend para reindexar os schemas.
