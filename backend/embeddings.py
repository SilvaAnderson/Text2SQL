# =============================================
# MÓDULO DE EMBEDDINGS
# =============================================
# Embeddings são representações numéricas (vetores) de textos.
# O modelo gemini-embedding-001 do Google converte texto → vetor de números.
#
# Por que usamos embeddings aqui?
#   - Temos vários esquemas de tabelas no banco
#   - Quando o usuário pergunta algo, precisamos saber QUAIS tabelas
#     são relevantes para aquela pergunta
#   - Em vez de mandar TODOS os esquemas pro Gemini (caro e lento),
#     usamos busca semântica para encontrar só as tabelas relevantes
#
# Modelo usado: models/gemini-embedding-001
#   - Gera vetores de 3072 dimensões
#   - Suporta task_type para otimizar o embedding conforme o uso:
#       RETRIEVAL_DOCUMENT  → textos que serão indexados (esquemas)
#       RETRIEVAL_QUERY     → texto da consulta do usuário

import numpy as np
import re
import time
import google.generativeai as genai
from backend.database_schemas import DATABASE_SCHEMAS


class EmbeddingService:
    """
    Serviço responsável por:
    1. Gerar embeddings de textos usando gemini-embedding-001 (Google)
    2. Calcular similaridade entre vetores (cosine similarity)
    3. Encontrar esquemas de tabelas relevantes para uma pergunta
    """

    def __init__(
        self,
        model: str = "models/gemini-embedding-001",
        wait_for_quota_reset: bool = True,
        max_wait_seconds: int = 90,
        max_retries: int = 2,
    ):
        """
        Inicializa o serviço de embeddings.
        
        Nota: a configuração da API key (ägenai.configure) é feita
        de forma global em main.py antes de qualquer chamada ao SDK.
        
        Args:
            model: Nome do modelo de embedding do Google
            wait_for_quota_reset: Se True, aguarda automaticamente em erros 429/quota
            max_wait_seconds: Limite máximo (segundos) por espera
            max_retries: Quantidade de tentativas extras após falha de quota
        """
        self.model = model
        self.wait_for_quota_reset = wait_for_quota_reset
        self.max_wait_seconds = max_wait_seconds
        self.max_retries = max_retries
        
        # Cache dos embeddings das tabelas
        # Calculamos uma vez e reutilizamos (evita chamadas desnecessárias à API)
        self._schema_embeddings: list[dict] = []

    @staticmethod
    def _is_quota_error(error_msg: str) -> bool:
        """Verifica se a mensagem indica erro de cota/rate limit."""
        text = error_msg.lower()
        return "quota" in text or "429" in text or "resource_exhausted" in text

    @staticmethod
    def _extract_retry_seconds(error_msg: str) -> float | None:
        """Extrai o valor de espera da mensagem 'retry in Xs' quando disponível."""
        match = re.search(r"retry in\s+([0-9]+(?:\.[0-9]+)?)s", error_msg, flags=re.IGNORECASE)
        if not match:
            return None
        return float(match.group(1))

    def generate_embedding(self, text: str, task_type: str = "RETRIEVAL_QUERY") -> list[float]:
        """
        Converte um texto em um vetor numérico (embedding).
        
        O modelo gemini-embedding-001 gera vetores de 3072 dimensões.
        Textos semanticamente similares terão vetores próximos no espaço.
        
        Args:
            text: Texto a ser convertido
            task_type: Tipo de tarefa para otimizar o embedding:
                - "RETRIEVAL_DOCUMENT": para textos indexados (esquemas das tabelas)
                - "RETRIEVAL_QUERY":    para a pergunta do usuário
                
        Returns:
            Lista de floats representando o vetor do texto (3072 dimensões)
        """
        # Limpamos o texto para remover excesso de espaços e quebras de linha
        text = text.replace("\n", " ").strip()
        
        # Chamada à API do Google para gerar o embedding (com retry opcional)
        # genai.embed_content é a função principal do SDK para embeddings
        result = None
        for attempt in range(self.max_retries + 1):
            try:
                result = genai.embed_content(
                    model=self.model,
                    content=text,
                    task_type=task_type   # informa ao modelo o contexto de uso
                )
                break
            except Exception as e:
                error_msg = str(e)
                can_retry = attempt < self.max_retries
                if not (self.wait_for_quota_reset and can_retry and self._is_quota_error(error_msg)):
                    raise

                retry_seconds = self._extract_retry_seconds(error_msg)
                wait_seconds = retry_seconds if retry_seconds is not None else 30.0
                wait_seconds = min(wait_seconds, float(self.max_wait_seconds))

                print(
                    f"[EmbeddingService] Quota/rate-limit detectado. "
                    f"Aguardando {wait_seconds:.1f}s antes da tentativa {attempt + 2}/{self.max_retries + 1}..."
                )
                time.sleep(wait_seconds)

        if result is None:
            raise RuntimeError("Falha ao gerar embedding após tentativas de retry.")
        
        # O SDK retorna um dicionário com a chave 'embedding'
        return result["embedding"]

    def cosine_similarity(self, vec_a: list[float], vec_b: list[float]) -> float:
        """
        Calcula a similaridade cosseno entre dois vetores.
        
        Similaridade cosseno mede o ângulo entre dois vetores:
        - Resultado 1.0 = vetores idênticos (textos muito similares)
        - Resultado 0.0 = vetores perpendiculares (textos sem relação)
        - Resultado -1.0 = vetores opostos
        
        Fórmula: cos(θ) = (A · B) / (|A| × |B|)
        """
        # Convertemos para arrays numpy para usar operações vetorizadas
        a = np.array(vec_a)
        b = np.array(vec_b)
        
        # Produto escalar dividido pelo produto das normas (magnitudes)
        dot_product = np.dot(a, b)
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        
        # Evitamos divisão por zero
        if norm_a == 0 or norm_b == 0:
            return 0.0
        
        return float(dot_product / (norm_a * norm_b))

    def build_schema_index(self) -> None:
        """
        Gera e armazena em cache os embeddings de todos os esquemas.
        
        Este método é chamado de forma LAZY: só executa na primeira
        requisição, não no startup — assim a API sobe mesmo sem saldo.
        Nas chamadas subsequentes, o cache já está pronto e não chama a API.
        """
        # Se o índice já foi construído, não faz nada (cache hit)
        if self._schema_embeddings:
            return

        print(f"[EmbeddingService] Construindo índice de {len(DATABASE_SCHEMAS)} esquemas...")
        
        self._schema_embeddings = []
        
        for schema in DATABASE_SCHEMAS:
            # Combinamos nome e descrição para gerar o embedding
            # A descrição é mais rica semanticamente que apenas o nome da tabela
            text_to_embed = f"Tabela: {schema['name']}\n{schema['description']}"
            
            # Usamos task_type RETRIEVAL_DOCUMENT porque estes são os documentos
            # que serão pesquisados (indexados)
            embedding = self.generate_embedding(
                text_to_embed,
                task_type="RETRIEVAL_DOCUMENT"
            )
            
            self._schema_embeddings.append({
                "name": schema["name"],
                "description": schema["description"],
                "ddl": schema["ddl"],
                "embedding": embedding
            })
            
            print(f"  [OK] Embedding gerado para tabela: {schema['name']}")
        
        print("[EmbeddingService] Índice construído com sucesso!")

    def find_relevant_schemas(self, question: str, top_k: int = 3) -> list[dict]:
        """
        Encontra as tabelas mais relevantes para uma pergunta.
        
        Processo:
        1. Gera o embedding da pergunta (task_type=RETRIEVAL_QUERY)
        2. Calcula similaridade com todos os esquemas no índice
        3. Retorna os top_k esquemas mais similares
        
        Args:
            question: Pergunta do usuário em linguagem natural
            top_k: Número máximo de esquemas a retornar
            
        Returns:
            Lista dos esquemas mais relevantes com seus DDLs
        """
        # Garantir que o índice foi construído
        if not self._schema_embeddings:
            raise RuntimeError(
                "Índice de schemas não foi construído. "
                "Chame build_schema_index() primeiro."
            )
        
        # Gera o embedding da pergunta do usuário
        # RETRIEVAL_QUERY é otimizado para consultas (diferente do documento)
        question_embedding = self.generate_embedding(
            question,
            task_type="RETRIEVAL_QUERY"
        )
        
        # Calcula a similaridade da pergunta com cada tabela
        similarities = []
        for schema_data in self._schema_embeddings:
            similarity = self.cosine_similarity(
                question_embedding,
                schema_data["embedding"]
            )
            similarities.append({
                "name": schema_data["name"],
                "ddl": schema_data["ddl"],
                "similarity": similarity
            })
        
        # Ordena do mais similar para o menos similar
        similarities.sort(key=lambda x: x["similarity"], reverse=True)
        
        # Retorna apenas os top_k mais relevantes
        return similarities[:top_k]
