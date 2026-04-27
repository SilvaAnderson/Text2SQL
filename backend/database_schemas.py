# =============================================
# ESQUEMAS DE BANCO DE DADOS (CONTEXTO)
# =============================================
# Este arquivo contém os esquemas dos bancos de dados disponíveis.
# O sistema usa embeddings para encontrar quais tabelas são
# relevantes para a pergunta do usuário.
#
# Como funciona:
#   1. Cada tabela tem uma descrição em texto
#   2. Geramos embeddings dessas descrições (vetores numéricos)
#   3. Quando o usuário faz uma pergunta, geramos o embedding dela
#   4. Encontramos as tabelas mais similares (busca semântica)
#   5. Enviamos essas tabelas como contexto para o Gemini

# --- Estrutura de dados ---
# Cada item é um dicionário com:
#   - name: nome da tabela
#   - description: descrição em linguagem natural (usada no embedding)
#   - ddl: definição SQL da tabela (CREATE TABLE)

DATABASE_SCHEMAS = [
    {
        "name": "clientes",
        "description": (
            "Tabela de clientes cadastrados no sistema. "
            "Contém informações pessoais como nome, email, CPF, "
            "endereço, telefone e data de cadastro. "
            "Customers table with personal info, email, registration date."
        ),
        "ddl": """
CREATE TABLE clientes (
    id          INT PRIMARY KEY AUTO_INCREMENT,
    nome        VARCHAR(100) NOT NULL,          -- Nome completo do cliente
    email       VARCHAR(150) UNIQUE NOT NULL,   -- Email para login e contato
    cpf         VARCHAR(14) UNIQUE,             -- CPF formatado: 000.000.000-00
    telefone    VARCHAR(20),
    endereco    VARCHAR(200),
    cidade      VARCHAR(100),
    estado      CHAR(2),                        -- Sigla do estado: SP, RJ, etc.
    created_at  DATETIME DEFAULT NOW()          -- Data de cadastro
);"""
    },
    {
        "name": "produtos",
        "description": (
            "Catálogo de produtos disponíveis para venda. "
            "Inclui nome, descrição, preço, estoque, categoria e SKU. "
            "Products catalog with price, stock quantity and category."
        ),
        "ddl": """
CREATE TABLE produtos (
    id          INT PRIMARY KEY AUTO_INCREMENT,
    sku         VARCHAR(50) UNIQUE NOT NULL,    -- Código único do produto
    nome        VARCHAR(200) NOT NULL,
    descricao   TEXT,
    preco       DECIMAL(10,2) NOT NULL,         -- Preço em R$
    estoque     INT DEFAULT 0,                  -- Quantidade em estoque
    categoria   VARCHAR(100),
    ativo       BOOLEAN DEFAULT TRUE,           -- Se o produto está disponível
    created_at  DATETIME DEFAULT NOW()
);"""
    },
    {
        "name": "pedidos",
        "description": (
            "Registro de pedidos/compras realizados pelos clientes. "
            "Contém status do pedido, valor total, data e forma de pagamento. "
            "Orders table with status, total value, payment method and dates."
        ),
        "ddl": """
CREATE TABLE pedidos (
    id              INT PRIMARY KEY AUTO_INCREMENT,
    cliente_id      INT NOT NULL,               -- FK para tabela clientes
    status          ENUM('pendente','pago','enviado','entregue','cancelado') DEFAULT 'pendente',
    valor_total     DECIMAL(10,2) NOT NULL,
    forma_pagamento VARCHAR(50),                -- 'cartao_credito', 'pix', 'boleto'
    endereco_entrega VARCHAR(200),
    created_at      DATETIME DEFAULT NOW(),
    updated_at      DATETIME DEFAULT NOW() ON UPDATE NOW(),
    FOREIGN KEY (cliente_id) REFERENCES clientes(id)
);"""
    },
    {
        "name": "itens_pedido",
        "description": (
            "Itens individuais de cada pedido. "
            "Relaciona pedidos com produtos, quantidade e preço unitário. "
            "Order items linking orders to products with quantity and unit price."
        ),
        "ddl": """
CREATE TABLE itens_pedido (
    id          INT PRIMARY KEY AUTO_INCREMENT,
    pedido_id   INT NOT NULL,                   -- FK para tabela pedidos
    produto_id  INT NOT NULL,                   -- FK para tabela produtos
    quantidade  INT NOT NULL DEFAULT 1,
    preco_unit  DECIMAL(10,2) NOT NULL,         -- Preço no momento da compra
    subtotal    DECIMAL(10,2) GENERATED ALWAYS AS (quantidade * preco_unit),
    FOREIGN KEY (pedido_id) REFERENCES pedidos(id),
    FOREIGN KEY (produto_id) REFERENCES produtos(id)
);"""
    },
    {
        "name": "funcionarios",
        "description": (
            "Registros de funcionários da empresa. "
            "Contém cargo, salário, departamento, data de admissão e CPF. "
            "Employees table with role, salary, department and hire date."
        ),
        "ddl": """
CREATE TABLE funcionarios (
    id              INT PRIMARY KEY AUTO_INCREMENT,
    nome            VARCHAR(100) NOT NULL,
    cpf             VARCHAR(14) UNIQUE NOT NULL,
    email           VARCHAR(150),
    cargo           VARCHAR(100),               -- Ex: 'Analista', 'Gerente'
    departamento    VARCHAR(100),
    salario         DECIMAL(10,2),
    data_admissao   DATE NOT NULL,
    data_demissao   DATE,                       -- NULL se ainda ativo
    ativo           BOOLEAN DEFAULT TRUE
);"""
    },
    {
        "name": "vendas_resumo",
        "description": (
            "View ou tabela resumo com métricas de vendas por período. "
            "Total vendido, quantidade de pedidos, ticket médio por mês/ano. "
            "Sales summary with total revenue, order count and average ticket by month."
        ),
        "ddl": """
CREATE VIEW vendas_resumo AS
SELECT
    YEAR(p.created_at)   AS ano,
    MONTH(p.created_at)  AS mes,
    COUNT(p.id)          AS total_pedidos,
    SUM(p.valor_total)   AS receita_total,
    AVG(p.valor_total)   AS ticket_medio,
    COUNT(DISTINCT p.cliente_id) AS clientes_unicos
FROM pedidos p
WHERE p.status != 'cancelado'
GROUP BY YEAR(p.created_at), MONTH(p.created_at);"""
    },
]
