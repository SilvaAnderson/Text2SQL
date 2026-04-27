# =============================================
# FRONTEND - STREAMLIT
# =============================================
# Interface web interativa para o Text2SQL.
# Streamlit converte código Python em uma página web automaticamente.
#
# Para rodar: streamlit run frontend/app.py

import requests
import streamlit as st

# =============================================
# CONFIGURAÇÃO DA PÁGINA
# =============================================
# st.set_page_config deve ser a PRIMEIRA chamada Streamlit no script
st.set_page_config(
    page_title="Text2SQL",
    page_icon="🗄️",
    layout="wide",           # Layout em largura total
    initial_sidebar_state="expanded"
)

# URL base do backend FastAPI
# Em produção, troque para o endereço real do servidor
API_BASE_URL = "http://localhost:8000"


# =============================================
# FUNÇÕES DE COMUNICAÇÃO COM O BACKEND
# =============================================

def call_api(question: str) -> dict:
    """
    Envia a pergunta para o backend FastAPI e retorna a resposta.
    
    Usamos a biblioteca 'requests' para fazer chamadas HTTP.
    É como um browser fazendo uma requisição, mas pelo código Python.
    
    Args:
        question: Pergunta do usuário
        
    Returns:
        Dicionário com sql, explanation, relevant_tables, confidence
        
    Raises:
        Exception: Se ocorrer erro de comunicação com o backend
    """
    endpoint = f"{API_BASE_URL}/query"
    
    # Payload = dados enviados no corpo da requisição (formato JSON)
    payload = {"question": question}
    
    # Faz requisição POST para o backend
    # timeout=60 → espera até 60 segundos pela resposta
    response = requests.post(endpoint, json=payload, timeout=60)
    
    # Verifica se a requisição foi bem-sucedida (status code 2xx)
    response.raise_for_status()
    
    # Converte a resposta JSON em dicionário Python
    return response.json()


def check_api_health() -> bool:
    """
    Verifica se o backend está online.
    Retorna True se estiver respondendo, False caso contrário.
    """
    try:
        response = requests.get(f"{API_BASE_URL}/health", timeout=5)
        return response.status_code == 200
    except Exception:
        return False


def get_available_schemas() -> list:
    """
    Busca a lista de schemas disponíveis no backend.
    """
    try:
        response = requests.get(f"{API_BASE_URL}/schemas", timeout=5)
        if response.status_code == 200:
            return response.json().get("schemas", [])
    except Exception:
        pass
    return []


# =============================================
# ESTILO CUSTOMIZADO (CSS)
# =============================================
# Streamlit permite injetar CSS para personalizar a aparência
st.markdown("""
<style>
    /* Estilo para o bloco de SQL */
    .sql-block {
        background-color: #1e1e1e;
        color: #f8f8f2;
        padding: 20px;
        border-radius: 8px;
        font-family: 'Consolas', 'Monaco', monospace;
        font-size: 14px;
        line-height: 1.5;
        overflow-x: auto;
        white-space: pre-wrap;
    }
    
    /* Barra de confiança */
    .confidence-high { color: #00c851; font-weight: bold; }
    .confidence-mid  { color: #ffbb33; font-weight: bold; }
    .confidence-low  { color: #ff4444; font-weight: bold; }
    
    /* Título principal */
    .main-title {
        font-size: 2.5rem;
        font-weight: bold;
        text-align: center;
        padding: 1rem 0;
    }
</style>
""", unsafe_allow_html=True)


# =============================================
# SIDEBAR - PAINEL LATERAL
# =============================================
with st.sidebar:
    st.title("⚙️ Configurações")
    
    # --- Status do backend ---
    st.subheader("🔌 Status do Backend")
    
    # Botão para verificar a conexão
    if st.button("Verificar Conexão", use_container_width=True):
        # st.spinner exibe um ícone de carregamento enquanto executa
        with st.spinner("Verificando..."):
            is_online = check_api_health()
        
        if is_online:
            st.success("✅ Backend conectado!")
        else:
            st.error("❌ Backend offline. Verifique se está rodando.")
    
    st.divider()
    
    # --- Schemas disponíveis ---
    st.subheader("📋 Tabelas Disponíveis")
    
    if st.button("Carregar Schemas", use_container_width=True):
        with st.spinner("Buscando schemas..."):
            schemas = get_available_schemas()
        
        if schemas:
            for schema in schemas:
                with st.expander(f"📌 {schema['name']}"):
                    st.write(schema['description'])
        else:
            st.warning("Não foi possível carregar os schemas.")
    
    st.divider()
    
    # --- Exemplos de perguntas ---
    st.subheader("💡 Exemplos de Perguntas")
    
    examples = [
        "Quais clientes fizeram mais de 5 pedidos?",
        "Qual o produto mais vendido em 2024?",
        "Mostre o faturamento mensal do último ano",
        "Quais funcionários têm salário acima de R$5000?",
        "List all customers from São Paulo",
        "What is the average order value?",
    ]
    
    # Guardamos o exemplo selecionado no session_state
    # st.session_state é como um 'armazenamento de sessão' que persiste
    # entre reruns do Streamlit
    for example in examples:
        if st.button(f"📝 {example}", use_container_width=True, key=f"ex_{example}"):
            st.session_state["example_question"] = example
            st.rerun()  # Reroda o script para atualizar o campo de texto
    
    st.divider()
    st.caption("🤖 Powered by Gemini + text-embedding-004")


# =============================================
# CONTEÚDO PRINCIPAL
# =============================================

# Título e descrição
st.markdown(
    '<div class="main-title">🗄️ Text2SQL</div>',
    unsafe_allow_html=True
)
st.markdown(
    "<p style='text-align: center; color: gray;'>"
    "Digite uma pergunta em português ou inglês e receba a query SQL correspondente."
    "</p>",
    unsafe_allow_html=True
)

st.divider()

# --- Campo de entrada ---
# Verifica se um exemplo foi selecionado na sidebar
default_question = st.session_state.get("example_question", "")

# text_area cria um campo de texto multilinha
question = st.text_area(
    label="💬 Sua pergunta:",
    value=default_question,
    placeholder=(
        "Ex: Quais foram os 10 produtos mais vendidos no último mês?\n"
        "Ex: Show me all customers who haven't placed orders in 90 days"
    ),
    height=100,
    help="Você pode perguntar em português ou inglês!"
)

# Limpa o exemplo após ser carregado no campo
if "example_question" in st.session_state:
    del st.session_state["example_question"]

# Colunas para centralizar o botão
col1, col2, col3 = st.columns([2, 1, 2])
with col2:
    submit = st.button(
        "🚀 Gerar SQL",
        use_container_width=True,
        type="primary"  # Botão azul de destaque
    )

# =============================================
# PROCESSAMENTO E EXIBIÇÃO DO RESULTADO
# =============================================

if submit:
    # Validação básica no frontend (antes de chamar a API)
    if not question or len(question.strip()) < 3:
        st.warning("⚠️ Por favor, digite uma pergunta com pelo menos 3 caracteres.")
    else:
        # st.spinner exibe um loading enquanto a API processa
        with st.spinner("🔄 Analisando sua pergunta e gerando SQL..."):
            try:
                # Chama o backend
                result = call_api(question.strip())
                
                # --- Exibição do resultado ---
                st.success("✅ Query gerada com sucesso!")
                
                st.divider()
                
                # Layout em duas colunas
                left_col, right_col = st.columns([3, 2])
                
                with left_col:
                    # --- SQL gerado ---
                    st.subheader("📄 Query SQL")
                    
                    # Exibe o SQL com destaque de sintaxe
                    # st.code faz highlight automático de SQL
                    st.code(result["sql"], language="sql")
                    
                    # Botão para copiar (feedback visual)
                    st.caption("💡 Clique no ícone de cópia no canto superior direito do bloco de código para copiar o SQL.")
                
                with right_col:
                    # --- Metadados da resposta ---
                    st.subheader("ℹ️ Detalhes")
                    
                    # Nível de confiança com cor dinâmica
                    confidence = result.get("confidence", 0)
                    confidence_pct = int(confidence * 100)
                    
                    # Escolhe cor baseado na confiança
                    if confidence >= 0.8:
                        conf_class = "confidence-high"
                        conf_emoji = "🟢"
                    elif confidence >= 0.6:
                        conf_class = "confidence-mid"
                        conf_emoji = "🟡"
                    else:
                        conf_class = "confidence-low"
                        conf_emoji = "🔴"
                    
                    st.metric(
                        label=f"{conf_emoji} Confiança",
                        value=f"{confidence_pct}%"
                    )
                    
                    # Tabelas utilizadas
                    tables = result.get("relevant_tables", [])
                    if tables:
                        st.write("**📊 Tabelas utilizadas:**")
                        for table in tables:
                            st.markdown(f"- `{table}`")
                    
                    st.divider()
                    
                    # Explicação em português
                    st.write("**📝 Explicação:**")
                    st.info(result.get("explanation", "Sem explicação disponível."))
                
            except requests.exceptions.ConnectionError:
                # Erro de conexão - backend não está rodando
                st.error(
                    "❌ **Não foi possível conectar ao backend.**\n\n"
                    "Certifique-se de que o backend está rodando:\n"
                    "```\nuvicorn backend.main:app --reload --port 8000\n```"
                )
            
            except requests.exceptions.HTTPError as e:
                # Erro HTTP (4xx, 5xx)
                st.error(f"❌ **Erro do servidor:** {e}")
                if e.response is not None:
                    try:
                        error_detail = e.response.json()
                        st.code(str(error_detail), language="json")
                    except Exception:
                        pass
            
            except Exception as e:
                # Outros erros inesperados
                st.error(f"❌ **Erro inesperado:** {str(e)}")

# Rodapé
st.divider()
st.markdown(
    "<p style='text-align: center; color: gray; font-size: 12px;'>"
    "Text2SQL • Powered by Google Gemini & text-embedding-004 • FastAPI + Streamlit"
    "</p>",
    unsafe_allow_html=True
)
