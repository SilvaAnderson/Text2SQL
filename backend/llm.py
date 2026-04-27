# =============================================
# MÓDULO LLM - INTEGRAÇÃO COM GEMINI
# =============================================
# Este módulo é responsável por enviar a pergunta do usuário
# para o Gemini junto com o contexto do banco de dados (schemas)
# e obter a query SQL gerada.
#
# Modelo usado: gemini-2.0-flash
#   - Mais rápido e barato que o Gemini Pro
#   - Suporta até 1M tokens de contexto
#   - Suporta resposta em JSON nativo (response_mime_type)
#
# Conceito de "prompt engineering":
#   O prompt aqui inclui:
#     1. System instruction (quem é o assistente e o que deve fazer)
#     2. Os esquemas das tabelas relevantes (contexto do banco)
#     3. A pergunta do usuário

import json
import re
import time
import google.generativeai as genai
from backend.schema import QueryResponse


class LLMService:
    """
    Serviço responsável por:
    1. Montar o prompt com o contexto dos esquemas
    2. Enviar para o Gemini (generate_content)
    3. Parsear e retornar a resposta estruturada
    """

    def __init__(
        self,
        model: str = "gemini-2.0-flash",
        wait_for_quota_reset: bool = True,
        max_wait_seconds: int = 90,
        max_retries: int = 2,
    ):
        """
        Inicializa o serviço LLM.
        
        Nota: a configuração da API key (genai.configure) é feita
        de forma global em main.py antes de qualquer chamada ao SDK.
        
        Args:
            model: Modelo Gemini a ser usado
            wait_for_quota_reset: Se True, aguarda automaticamente em erros 429/quota
            max_wait_seconds: Limite máximo (segundos) por espera
            max_retries: Quantidade de tentativas extras após falha de quota
        """
        self.model_name = model
        self.wait_for_quota_reset = wait_for_quota_reset
        self.max_wait_seconds = max_wait_seconds
        self.max_retries = max_retries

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

    def _build_system_instruction(self, relevant_schemas: list[dict]) -> str:
        """
        Monta a system instruction (instruções para o Gemini).
        
        No Gemini, "system_instruction" define o comportamento base do modelo,
        separado das mensagens do usuário.
        
        Args:
            relevant_schemas: Lista de schemas encontrados pelo EmbeddingService
            
        Returns:
            String com a system instruction completa
        """
        # Juntamos os DDLs das tabelas relevantes
        schemas_text = "\n\n".join([
            f"-- Tabela: {s['name']}\n{s['ddl']}"
            for s in relevant_schemas
        ])
        
        return f"""Você é um especialista em SQL com amplo conhecimento em bancos de dados relacionais.
Seu objetivo é converter perguntas em linguagem natural (português ou inglês) para queries SQL precisas e eficientes.

## ESQUEMAS DISPONÍVEIS:
{schemas_text}

## REGRAS:
1. Use APENAS as tabelas e colunas presentes nos esquemas acima
2. Escreva SQL padrão compatível com MySQL/PostgreSQL
3. Inclua comentários SQL (--) para explicar partes complexas
4. Se a pergunta for ambígua, faça a interpretação mais razoável
5. Prefira JOINs explícitos (INNER JOIN, LEFT JOIN) em vez de vírgulas no FROM
6. Use aliases descritivos nas tabelas (ex: c para clientes, p para pedidos)

## FORMATO DE RESPOSTA:
Responda SOMENTE com um JSON válido no formato abaixo, sem texto adicional:
{{
    "sql": "SELECT ... FROM ... WHERE ...",
    "explanation": "Explicação em português do que a query faz",
    "relevant_tables": ["tabela1", "tabela2"],
    "confidence": 0.95
}}

O campo "confidence" deve refletir sua confiança na query (0.0 a 1.0):
- 1.0: Pergunta clara, esquema perfeito
- 0.7-0.9: Pequenas ambiguidades resolvidas
- 0.5-0.7: Interpretações necessárias
- < 0.5: Alta incerteza, responda mesmo assim"""

    def generate_sql(self, question: str, relevant_schemas: list[dict]) -> QueryResponse:
        """
        Envia a pergunta para o Gemini e retorna a query SQL gerada.
        
        Como funciona o generate_content do Gemini:
        - Criamos um GenerativeModel com system_instruction e GenerationConfig
        - Chamamos model.generate_content(prompt) com a pergunta do usuário
        - response_mime_type="application/json" força o modelo a retornar JSON
        
        Args:
            question: Pergunta do usuário
            relevant_schemas: Schemas relevantes encontrados pelo EmbeddingService
            
        Returns:
            QueryResponse com o SQL gerado e metadados
        """
        # Monta a system instruction com os schemas relevantes
        system_instruction = self._build_system_instruction(relevant_schemas)
        
        print(f"[LLMService] Enviando pergunta para {self.model_name}...")
        print(f"[LLMService] Schemas relevantes: {[s['name'] for s in relevant_schemas]}")
        
        # Cria o modelo com configurações de geração
        # GenerativeModel é recriado a cada chamada para garantir que a
        # system_instruction (que inclui os schemas) esteja atualizada
        model = genai.GenerativeModel(
            model_name=self.model_name,
            
            # system_instruction = instruções base do assistente
            system_instruction=system_instruction,
            
            generation_config=genai.GenerationConfig(
                # response_mime_type força o modelo a retornar JSON válido
                response_mime_type="application/json",
                
                # temperature baixa = respostas mais determinísticas
                # Para SQL queremos consistência, não criatividade
                temperature=0.1,
                
                # Máximo de tokens na resposta
                # 1 token ≈ 4 caracteres
                max_output_tokens=1000,
            )
        )
        
        # Envia a pergunta do usuário para o modelo com retry opcional em quota.
        response = None
        for attempt in range(self.max_retries + 1):
            try:
                response = model.generate_content(
                    f"Gere a query SQL para: {question}"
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
                    f"[LLMService] Quota/rate-limit detectado. "
                    f"Aguardando {wait_seconds:.1f}s antes da tentativa {attempt + 2}/{self.max_retries + 1}..."
                )
                time.sleep(wait_seconds)

        if response is None:
            raise RuntimeError("Falha ao obter resposta do Gemini após tentativas de retry.")
        
        # Extrai o texto da resposta
        raw_content = response.text
        
        print(f"[LLMService] Resposta recebida do Gemini.")
        
        # Remove blocos de código markdown caso o modelo os inclua
        # (ex: ```json ... ```) para garantir parsing correto
        raw_content = re.sub(r"```(?:json)?\s*", "", raw_content).strip()
        raw_content = raw_content.replace("```", "").strip()
        
        # Converte o JSON retornado pelo Gemini em um dicionário Python
        try:
            data = json.loads(raw_content)
        except json.JSONDecodeError as e:
            raise ValueError(f"Gemini retornou JSON inválido: {e}\nConteúdo: {raw_content}")
        
        # Valida e retorna como QueryResponse (Pydantic faz a validação)
        return QueryResponse(
            sql=data.get("sql", "-- Não foi possível gerar a query"),
            explanation=data.get("explanation", "Sem explicação disponível"),
            relevant_tables=data.get("relevant_tables", []),
            confidence=data.get("confidence", 0.5)
        )
