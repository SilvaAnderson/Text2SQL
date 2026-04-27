# =============================================
# MODELOS DE DADOS (SCHEMA)
# =============================================
# Este arquivo define as estruturas de dados usadas
# na comunicação entre frontend e backend.
# Utilizamos Pydantic para validação automática dos dados.

from pydantic import BaseModel, Field
from typing import Optional


# --- Modelo de requisição ---
# Define o que o frontend ENVIA para o backend
class QueryRequest(BaseModel):
    """
    Representa a pergunta do usuário que será convertida em SQL.
    
    Exemplo de uso:
        {
            "question": "Quais clientes compraram mais de R$1000 em janeiro?",
            "schema_hint": "ecommerce"  # opcional
        }
    """
    question: str = Field(
        ...,  # "..." significa campo obrigatório no Pydantic
        min_length=3,
        max_length=1000,
        description="Pergunta em linguagem natural (português ou inglês)"
    )
    schema_hint: Optional[str] = Field(
        default=None,
        description="Nome do esquema/banco de dados para focar a busca"
    )


# --- Modelo de resposta ---
# Define o que o backend RETORNA para o frontend
class QueryResponse(BaseModel):
    """
    Contém o SQL gerado e metadados da resposta.
    
    Exemplo de uso:
        {
            "sql": "SELECT * FROM clientes WHERE total_compras > 1000",
            "explanation": "Esta query busca clientes com total de compras acima de R$1000",
            "relevant_tables": ["clientes", "pedidos"],
            "confidence": 0.95
        }
    """
    sql: str = Field(description="Query SQL gerada pelo modelo")
    explanation: str = Field(description="Explicação em português do que a query faz")
    relevant_tables: list[str] = Field(
        default=[],
        description="Lista de tabelas usadas na query"
    )
    confidence: float = Field(
        default=1.0,
        ge=0.0,  # greater or equal (maior ou igual)
        le=1.0,  # less or equal (menor ou igual)
        description="Nível de confiança do modelo (0 a 1)"
    )


# --- Modelo de erro ---
class ErrorResponse(BaseModel):
    """
    Estrutura padrão para respostas de erro da API.
    """
    error: str = Field(description="Mensagem de erro")
    detail: Optional[str] = Field(
        default=None,
        description="Detalhes técnicos do erro (para debug)"
    )


# --- Modelo de health check ---
class HealthResponse(BaseModel):
    """
    Usado pelo endpoint /health para verificar se a API está rodando.
    """
    status: str
    message: str
