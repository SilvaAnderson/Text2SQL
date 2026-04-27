# =============================================
# MAIN - APLICAÇÃO FASTAPI (BACKEND)
# =============================================
# Ponto de entrada do backend.
# O FastAPI cria automaticamente a documentação em /docs (Swagger UI)
# e /redoc (ReDoc) - acesse esses endpoints para testar a API!
#
# Para rodar: uvicorn backend.main:app --reload --port 8000

from contextlib import asynccontextmanager

import google.generativeai as genai
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend.schema import QueryRequest, QueryResponse, HealthResponse, ErrorResponse
from backend.embeddings import EmbeddingService
from backend.llm import LLMService

# =============================================
# CONFIGURAÇÃO
# =============================================
# Carregamos as variáveis de ambiente do arquivo .env
import os
from dotenv import load_dotenv

load_dotenv()  # Lê o arquivo .env e popula os os.environ

GOOGLE_API_KEY  = os.getenv("GOOGLE_API_KEY")
GEMINI_MODEL    = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "models/gemini-embedding-001")
WAIT_FOR_QUOTA_RESET = os.getenv("WAIT_FOR_QUOTA_RESET", "true").lower() == "true"
QUOTA_MAX_WAIT_SECONDS = int(os.getenv("QUOTA_MAX_WAIT_SECONDS", "90"))
QUOTA_MAX_RETRIES = int(os.getenv("QUOTA_MAX_RETRIES", "2"))

if not GOOGLE_API_KEY:
    raise EnvironmentError(
        "GOOGLE_API_KEY não encontrada! "
        "Obtenha sua chave em https://aistudio.google.com/app/apikey "
        "e adicione ao arquivo .env"
    )

# Configura o SDK do Google de forma global.
# A partir daqui, todas as chamadas genai.* usarão esta chave.
genai.configure(api_key=GOOGLE_API_KEY)

# =============================================
# INICIALIZAÇÃO DOS SERVIÇOS
# =============================================
# Criamos os serviços uma vez e reutilizamos em todas as requisições.
# Não precisamos passar um client explícito — o SDK já está configurado.

# Serviço de embeddings (gemini-embedding-001)
embedding_service = EmbeddingService(
    model=EMBEDDING_MODEL,
    wait_for_quota_reset=WAIT_FOR_QUOTA_RESET,
    max_wait_seconds=QUOTA_MAX_WAIT_SECONDS,
    max_retries=QUOTA_MAX_RETRIES,
)

# Serviço LLM (Gemini)
llm_service = LLMService(
    model=GEMINI_MODEL,
    wait_for_quota_reset=WAIT_FOR_QUOTA_RESET,
    max_wait_seconds=QUOTA_MAX_WAIT_SECONDS,
    max_retries=QUOTA_MAX_RETRIES,
)


# =============================================
# LIFESPAN - EVENTOS DE STARTUP/SHUTDOWN
# =============================================
# O "lifespan" é executado quando a aplicação inicia e quando encerra.
# Usamos para construir o índice de embeddings no startup.
# Isso garante que o índice esteja pronto antes de receber requisições.

@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- STARTUP: executado quando a API inicia ---
    print("=" * 50)
    print("  TEXT2SQL API - Iniciando...")
    print("=" * 50)
    print(f"  Modelo Gemini: {GEMINI_MODEL}")
    print(f"  Modelo Embedding: {EMBEDDING_MODEL}")
    print()
    # O índice de embeddings é construído de forma LAZY:
    # será gerado na primeira requisição, não aqui no startup.
    # Isso evita falhas de inicialização por problemas de quota/rede.
    print("  Índice de schemas: será construído na primeira requisição (lazy).")
    print()
    print("  API pronta para receber requisições!")
    print("  Documentação: http://localhost:8000/docs")
    print("=" * 50)
    
    yield  # A aplicação fica ativa aqui
    
    # --- SHUTDOWN: executado quando a API encerra ---
    print("Text2SQL API encerrada.")


# =============================================
# CRIAÇÃO DA APLICAÇÃO FASTAPI
# =============================================
app = FastAPI(
    title="Text2SQL API",
    description=(
        "Converte perguntas em linguagem natural (PT/EN) para queries SQL "
        "usando Gemini e busca semântica com embeddings."
    ),
    version="1.0.0",
    lifespan=lifespan
)

# --- CORS (Cross-Origin Resource Sharing) ---
# Permite que o frontend (Streamlit na porta 8501) acesse o backend (porta 8000)
# Sem isso, o browser bloquearia as requisições por segurança
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],      # Em produção, especifique o domínio exato
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================
# ENDPOINTS DA API
# =============================================

@app.get("/", response_model=HealthResponse, tags=["Status"])
async def root():
    """Endpoint raiz - verifica se a API está online."""
    return HealthResponse(
        status="online",
        message="Text2SQL API está rodando! Acesse /docs para ver a documentação."
    )


@app.get("/health", response_model=HealthResponse, tags=["Status"])
async def health_check():
    """
    Health check - usado para monitoramento.
    Ferramentas como Docker e Kubernetes consultam este endpoint
    para saber se a aplicação está saudável.
    """
    schemas_loaded = len(embedding_service._schema_embeddings)
    return HealthResponse(
        status="healthy",
        message=f"API operacional. {schemas_loaded} schemas indexados."
    )


@app.post(
    "/query",
    response_model=QueryResponse,
    responses={400: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
    tags=["SQL Generation"],
    summary="Converte pergunta em SQL",
    description=(
        "Recebe uma pergunta em linguagem natural (português ou inglês) "
        "e retorna a query SQL correspondente usando Gemini + embeddings."
    )
)
async def generate_sql(request: QueryRequest):
    """
    Endpoint principal: converte pergunta em SQL.
    
    Fluxo:
    1. Recebe a pergunta do usuário
    2. Usa embeddings para encontrar as tabelas relevantes
    3. Envia pergunta + schemas para o Gemini
    4. Retorna a query SQL gerada
    """
    print(f"\n[API] Nova requisição - Pergunta: '{request.question}'")
    
    try:
        # PASSO 1: Construção lazy do índice (só na primeira chamada)
        # Se o índice ainda não foi gerado, build_schema_index() o cria agora.
        # Nas chamadas seguintes, o cache já existe e retorna imediatamente.
        embedding_service.build_schema_index()

        # PASSO 2: Busca semântica - encontrar tabelas relevantes
        # O EmbeddingService gera o embedding da pergunta e compara
        # com os embeddings das tabelas, retornando as mais similares
        print("[API] Buscando schemas relevantes...")
        relevant_schemas = embedding_service.find_relevant_schemas(
            question=request.question,
            top_k=3  # Pega as 3 tabelas mais relevantes
        )
        
        table_names = [s["name"] for s in relevant_schemas]
        print(f"[API] Schemas encontrados: {table_names}")
        
        # PASSO 3: Geração do SQL com o Gemini
        # O LLMService monta o prompt com os schemas e chama a API
        print("[API] Gerando SQL com Gemini...")
        result = llm_service.generate_sql(
            question=request.question,
            relevant_schemas=relevant_schemas
        )
        
        print(f"[API] SQL gerado com confiança: {result.confidence}")
        return result
    
    except ValueError as e:
        # Erros de validação ou parsing da resposta do modelo
        raise HTTPException(status_code=400, detail=str(e))
    
    except Exception as e:
        # Erros inesperados (problemas de rede, API indisponível, etc.)
        error_msg = str(e)
        print(f"[API] ERRO: {error_msg}")

        # Mensagem amigável para erro de quota do Google
        if "quota" in error_msg.lower() or "429" in error_msg or "RESOURCE_EXHAUSTED" in error_msg:
            raise HTTPException(
                status_code=402,
                detail=(
                    "Cota da API Google AI esgotada. "
                    "Verifique seu plano em https://aistudio.google.com "
                    "ou aguarde o reset da cota."
                )
            )

        raise HTTPException(
            status_code=500,
            detail=f"Erro interno ao processar a requisição: {error_msg}"
        )


@app.get("/schemas", tags=["Info"])
async def list_schemas():
    """
    Lista todos os schemas disponíveis no sistema.
    Útil para saber quais tabelas o sistema conhece.
    """
    return {
        "schemas": [
            {
                "name": s["name"],
                "description": s["description"]
            }
            for s in embedding_service._schema_embeddings
        ],
        "total": len(embedding_service._schema_embeddings)
    }
