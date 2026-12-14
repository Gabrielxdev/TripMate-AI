
import os

# certifi fornece um arquivo de certificados-raiz confiaveis, usado para validar
# a identidade de sites em conexoes HTTPS.
import certifi

# python-dotenv le configuracoes de um arquivo .env e as disponibiliza como
# variaveis de ambiente, por exemplo chaves de API e URLs de banco de dados.
from dotenv import load_dotenv
import psycopg

# Carrega as variaveis do .env para que os.environ e os.getenv() possam le-las.
load_dotenv()

# certifi.where() retorna o caminho do pacote de certificados confiaveis.
# Estas variaveis indicam a bibliotecas SSL e requests qual arquivo usar para
# verificar certificados ao estabelecer conexoes HTTPS. A configuracao vale
# para este processo Python e, normalmente, para processos que ele iniciar.
os.environ["SSL_CERT_FILE"] = certifi.where()
os.environ["REQUESTS_CA_BUNDLE"] = certifi.where()


# typing contem recursos para descrever tipos e ajudar ferramentas como
# Pylance a verificar o formato dos dados; as anotacoes nao validam valores
# automaticamente durante a execucao.
from typing import TypedDict, Annotated

# operator oferece funcoes que representam operacoes comuns. Em grafos
# LangGraph, operator.add pode ser usado como reducer para combinar valores
# novos com os ja existentes em um campo do estado.
import operator

# uuid gera identificadores unicos; por exemplo, pode identificar uma conversa
# ou execucao. Importar o modulo nao gera um UUID ate uma funcao ser chamada.
import uuid


# Tipos de mensagens usados pelo LangChain para representar conversas:
# AnyMessage aceita diferentes tipos de mensagem; os demais representam os
# papeis humano, assistente (IA) e sistema dentro de uma conversa.
from langchain_core.messages import (
    AnyMessage,
    HumanMessage,
    AIMessage,
    SystemMessage,
)


# LangGraph representa um fluxo de trabalho como um grafo de estado:
# - StateGraph define o tipo/formato do estado compartilhado pelos passos;
# - nos sao funcoes que leem ou atualizam esse estado;
# - arestas definem qual no executa em seguida.
from langgraph.graph import StateGraph, START, END

# START e END sao marcadores especiais para indicar, respectivamente, o ponto
# de entrada e os pontos de encerramento do grafo.
# PostgresSaver e um checkpointer: salva estados em PostgreSQL para permitir
# persistencia e retomada de execucoes. Ele precisa ser configurado ao compor
# o grafo; importa-lo, sozinho, ainda nao cria conexao nem salva dados.
from langgraph.checkpoint.postgres import PostgresSaver

# psycopg e o driver que permite ao Python se comunicar com o PostgreSQL.
# dict_row e um "row factory": ao configurar a conexao para usá-lo, cada linha
# retornada por uma consulta pode ser acessada pelo nome da coluna
# (por exemplo, row["id"]), em vez de somente pela posicao (row[0]).
from psycopg.rows import dict_row


from langchain_groq import ChatGroq
from tools.tavily_tool import tavily_search 
from tools.flight_tool import search_flights 


# ============================================================================
# State: a "ficha" compartilhada entre os nos do grafo
# ============================================================================
#
# PENSE ASSIM: o grafo tem quatro etapas (os nos) que rodam uma depois da outra.
# Todas usam a MESMA ficha de papel. Cada etapa escreve o que descobriu em um
# campo da ficha e a entrega para a proxima etapa.
#
# TravelState e o MODELO dessa ficha: diz quais campos existem e que tipo de
# dado cada campo deve guardar.

# Exemplo de como a ficha COMECA (montada por run_travel_agent):
#   {
#       "user_query": "Plan a 5 days trip from Dhaka to Tokyo.",
#       "messages": [HumanMessage("Plan a 5 days trip from Dhaka to Tokyo.")],
#       "flight_results": "",
#       "hotel_results": "",
#       "itinerary": "",
#       "llm_calls": 0,
#   }
#
# Exemplo de como a ficha FICA depois de cada no:
#   depois do flight_agent:    flight_results = "Live flights from DAC to NRT..."
#   depois do hotel_agent:     hotel_results  = "1. **Top Budget Hotels in Tokyo**..."
#   depois do itinerary_agent: itinerary      = "Day 1: arrive in Tokyo..."
#   depois do final_agent:     messages ganha a resposta final do LLM

# ---------------------------------------------------------------------------
# TypedDict: o que ele e de verdade
# ---------------------------------------------------------------------------
# E um dicionario com "contrato": declara quais chaves existem e o tipo de cada
# uma. Em tempo de execucao ele e apenas um dict comum. O Python nao impede
# que user_query receba um numero.
#
#   Exemplo: ficha["user_query"] = 123 roda sem erro.
#            Só o editor (Pylance) mostra um aviso de tipo.

# ---------------------------------------------------------------------------
# Annotated[list[AnyMessage], operator.add]: o "regulamento" do campo messages
# ---------------------------------------------------------------------------
# Annotated junta um tipo (list[AnyMessage]) com uma instrucao extra para o
# LangGraph (operator.add). A instrucao diz COMO combinar valores novos com os
# antigos.
#
# Sem o regulamento, um no que devolve messages=[nova] substituiria a lista.
# Com operator.add, o LangGraph faz: lista antiga + [nova].
#
#   lista antiga:  ["Oi"]
#   no devolve:    ["Como posso ajudar?"]
#   resultado:     ["Oi", "Como posso ajudar?"]
#
# Os outros campos nao tem esse regulamento. Quando um no devolve
# flight_results="X", o valor antigo e SUBSTITUIDO por "X".

class TravelState(TypedDict):
    # Historico de mensagens da conversa. Acumula (ver o regulamento acima).
    # A ultima mensagem da lista e a resposta final que run_travel_agent devolve.
    messages: Annotated[list[AnyMessage], operator.add]

    # Pedido original do usuario. Preenchido no inicio e lido por todos os nos.
    # Exemplo: "Plan a 5 days trip from Dhaka to Tokyo."
    user_query: str

    # Texto com os voos encontrados, preenchido pelo flight_agent.
    # Exemplo: "Live flights from DAC to NRT\n\nAirline: ..."
    flight_results: str

    # Texto com os hoteis encontrados, preenchido pelo hotel_agent.
    # Exemplo: "1. **Top Budget Hotels in Tokyo**\n   https://..."
    hotel_results: str

    # Roteiro dia a dia criado pelo itinerary_agent (LLM).
    # E um resultado INTERMEDIARIO, nao a resposta final.
    # Exemplo: "Day 1: arrive in Tokyo, check in near Shinjuku..."
    itinerary: str

    # Contador de passos executados. Cada no que roda soma 1, mesmo os que nao
    # chamam o LLM (flight_agent e hotel_agent). Por isso o nome engana: o
    # numero conta passos, nao chamadas reais ao modelo.
    # Exemplo: depois dos quatro nos, o valor e 4.
    llm_calls: int


def get_database_url():
    # Busca a URL de conexao configurada no ambiente ou carregada do arquivo .env.
    # os.getenv retorna None se a variavel nao estiver definida.
    database_url = os.getenv("DATABASE_URL")

    # Uma URL vazia ou ausente impede a conexao; lancamos um erro claro
    # em vez de deixar a falha aparecer mais tarde no driver do PostgreSQL.
    if not database_url:
        raise ValueError(
            "DATABASE_URL is missing. Please add your Render PostgreSQL "
            "External Database URL to your environment variables."
        )

    # remove espacos extras e aspas usadas para proteger o valor no arquivo .env.
    # Exemplo: uma URL que termina com "require"" vira "require".
    database_url = database_url.strip().strip("\"'")

    # PostgreSQL hospedado, como o do Render, pode exigir conexao criptografada.
    # Se a URL ainda nao definir sslmode, vamos acrescentar sslmode=require.
    if "sslmode=" not in database_url:
        # Parametros de URL comecam depois de "?". Se ja houver parametros,
        # usamos "&" para adicionar mais um; caso contrario, usamos "?".
        separator = "&" if "?" in database_url else "?"

        # A f-string combina a URL original, o separador correto e o parametro SSL.
        database_url = f"{database_url}{separator}sslmode=require"

    # Devolve a URL pronta para ser usada ao abrir a conexao com PostgreSQL.
    return database_url

url = get_database_url()


GROC_API_KEY = os.getenv("GROQ_API_KEY")
if not GROC_API_KEY:
    raise ValueError("GROQ_API_KEY is missing. Please add your Groq API key to your environment variables.")



#llm 

llm = ChatGroq(
    model = "openai/gpt-oss-120b",
    api_key = GROC_API_KEY,
)



# flight agent
def flight_agent(state: TravelState):
    # O estado recebido pelo agente contem os dados compartilhados pelo grafo.
    # Aqui, pegamos somente a consulta digitada pelo usuario.
    query = state["user_query"]

    # Chamamos a funcao search_flights e enviamos a consulta para ela.
    # A funcao pesquisa voos e devolve o resultado, que fica em flight_data.
    flight_data = search_flights(query)

    # O agente devolve apenas os campos do estado que foram atualizados.
    # O LangGraph usa esse retorno para combinar essas alteracoes com o estado.
    return {
        # Salva o resultado da busca no campo flight_results.
        "flight_results": flight_data,

        # Adiciona uma mensagem ao historico da conversa.
        # Como messages usa operator.add, essa nova mensagem sera concatenada
        # ao historico existente em vez de substituir todas as mensagens antigas.
        "messages": [
            AIMessage(content="Flight results fetched.")
        ],

        # state.get("llm_calls", 0) busca o contador atual.
        # O valor 0 sera usado apenas quando llm_calls ainda nao existir.
        # Somamos 1 para registrar que este agente fez uma nova chamada.
        "llm_calls": state.get("llm_calls", 0) + 1
    }


# Hotel agent
def hotel_agent(state: TravelState):
    # O estado recebido pelo agente contem os dados compartilhados pelo grafo.
    # A consulta do usuario sera usada para pedir hospedagens relacionadas
    # ao destino ou ao roteiro informado.
    query = f"Best hotels for {state['user_query']}"

    # tavily_search recebe a consulta completa e procura informacoes sobre
    # hospedagens. O resultado devolvido pela ferramenta fica em hotel_results.
    hotel_results = tavily_search(query)

    # O agente devolve somente os campos que devem ser atualizados no estado.
    # O LangGraph combina esse retorno com o estado atual do grafo.
    return {
        # Guarda o texto encontrado pela pesquisa de hospedagens.
        "hotel_results": hotel_results,

        # Adiciona uma nova mensagem ao historico da conversa.
        # messages usa operator.add, entao essa mensagem sera concatenada
        # com as mensagens anteriores em vez de substituir o historico.
        "messages": [
            AIMessage(content="Hotel information fetched.")
        ],

        # Busca o numero atual de chamadas ao modelo.
        # Se llm_calls ainda nao existir, state.get usa 0 como valor inicial.
        # Somamos 1 para registrar uma nova chamada feita pelo agente.
        "llm_calls": state.get("llm_calls", 0) + 1
    }


# =========================
# Itinerary Agent
# =========================

def itinerary_agent(state: TravelState):
    # Criamos um prompt usando uma f-string, pois precisamos inserir dados
    # atuais do estado dentro do texto enviado ao modelo de linguagem.
    # As linhas entre """ formam o texto que sera enviado ao modelo.
    # "Create a complete travel itinerary." informa a tarefa principal.
    # "User Query:" identifica a pergunta original do usuario.
    # "Flight Results:" identifica os dados encontrados sobre voos.
    # "Hotel Results:" identifica os dados encontrados sobre hospedagens.
    # A ultima instrucao pede um roteiro pratico, economico e facil de seguir.
    prompt = f"""
Create a complete travel itinerary.

User Query:
{state['user_query']}

Flight Results:
{state['flight_results']}

Hotel Results:
{state['hotel_results']}

Make the itinerary practical, budget-aware, and easy to follow.
"""

    # invoke envia as mensagens ao modelo llm e aguarda a resposta.
    # A lista contem duas mensagens com papeis diferentes.
    response = llm.invoke([
        # SystemMessage define o comportamento geral da IA.
        # Neste caso, ela deve agir como uma especialista em planejamento de viagens.
        SystemMessage(content="You are an expert travel planner."),

        # HumanMessage representa a mensagem enviada pelo usuario.
        # O prompt completo, com consulta, voos e hotéis, é colocado aqui.
        HumanMessage(content=prompt)
    ])

    # O agente devolve somente os campos do estado que foram atualizados.
    return {
        # response.content contem o texto criado pelo modelo.
        # Esse texto e salvo no campo itinerary como o roteiro final.
        "itinerary": response.content,

        # Adiciona a resposta completa da IA ao historico de mensagens.
        # Como messages usa operator.add, o LangGraph concatena essa resposta
        # com as mensagens anteriores em vez de substituir o historico.
        "messages": [response],

        # Busca o numero atual de chamadas ao modelo.
        # Se llm_calls ainda nao existir, usa 0 como valor inicial.
        # Somamos 1 para registrar esta chamada ao llm.invoke.
        "llm_calls": state.get("llm_calls", 0) + 1
    }

# =========================
# Final Response Agent
# =========================

def final_agent(state: TravelState):
    # Criamos o prompt final usando uma f-string.
    # O prompt junta todas as informacoes coletadas pelos agentes anteriores.
    # "Generate..." informa a tarefa principal.
    # "User Request:" identifica a pergunta original do usuario.
    # "Flights:" e "Hotels:" identificam os resultados das buscas.
    # "Itinerary:" identifica o roteiro criado pelo itinerary_agent.
    # As secoes finais indicam como a resposta deve ser organizada.
    final_prompt = f"""
Generate the final travel response for the user.

User Request:
{state['user_query']}

Flights:
{state['flight_results']}

Hotels:
{state['hotel_results']}

Itinerary:
{state['itinerary']}

Format the final answer beautifully using these sections:

1. Trip Summary
2. Flight Information
3. Hotel Suggestions
4. Day-by-Day Itinerary
5. Estimated Budget
6. Final Recommendations

Important:
- Be clear and practical.
- Mention that live flight API may not provide ticket prices if pricing is unavailable.
- Keep the response useful for real travel planning.
"""

    # invoke envia o prompt ao modelo de linguagem e aguarda a resposta.
    # A lista possui uma mensagem de sistema e uma mensagem humana.
    response = llm.invoke([
        # SystemMessage define o papel da IA.
        # Aqui, ela deve se comportar como uma assistente profissional de viagens.
        SystemMessage(content="You are a professional AI travel booking assistant."),

        # HumanMessage envia ao modelo o prompt com todos os dados da viagem.
        HumanMessage(content=final_prompt)
    ])

    # O agente devolve somente os campos que precisam ser atualizados.
    return {
        # Adiciona a resposta final da IA ao historico de mensagens.
        # Como messages usa operator.add, o LangGraph concatena a resposta
        # com as mensagens anteriores em vez de substituir o historico.
        "messages": [response],

        # Busca o numero atual de chamadas ao modelo.
        # Se llm_calls ainda nao existir, usa 0 como valor inicial.
        # Somamos 1 para registrar esta chamada ao llm.invoke.
        "llm_calls": state.get("llm_calls", 0) + 1
    }


#build graph

graph = StateGraph(TravelState)

graph.add_node("flight_agent", flight_agent)
graph.add_node("hotel_agent", hotel_agent)
graph.add_node("itinerary_agent", itinerary_agent)
graph.add_node("final_agent", final_agent)

# Esta aresta liga o inicio do grafo ao primeiro agente.
# Quando o grafo iniciar, a execucao comeca pelo flight_agent.
graph.add_edge(START, "flight_agent")

# Depois que flight_agent terminar, o grafo chama hotel_agent.
graph.add_edge("flight_agent", "hotel_agent")

# Depois que hotel_agent terminar, o grafo chama itinerary_agent.
graph.add_edge("hotel_agent", "itinerary_agent")

# Depois que itinerary_agent terminar, o grafo chama final_agent.
graph.add_edge("itinerary_agent", "final_agent")

# Quando final_agent terminar, o grafo chega ao fim da execucao.
graph.add_edge("final_agent", END)

# =========================
# PostgreSQL Checkpointer
# =========================
# Busca a URL do banco usando a funcao criada anteriormente.
# Essa URL sera usada para abrir a conexao com o PostgreSQL.
DATABASE_URL = get_database_url()

# Abre uma conexao real com o banco PostgreSQL.
# autocommit=True faz cada operacao ser confirmada automaticamente.
# row_factory=dict_row faz cada linha ser retornada como um dicionario.
_conn = psycopg.connect(
    DATABASE_URL,
    autocommit=True,
    row_factory=dict_row
)

# Cria o objeto que salva o estado do grafo no PostgreSQL.
# PostgresSaver recebe a conexao aberta anteriormente.
checkpointer = PostgresSaver(_conn)

# Cria as tabelas necessarias para o checkpointer, caso ainda nao existam.
checkpointer.setup()

# Compila o grafo para transforma-lo em um objeto pronto para execucao.
# O checkpointer permite salvar e recuperar o progresso da conversa.
travel_graph = graph.compile(checkpointer=checkpointer)


# ============================================================================
# Function for FastAPI
# ============================================================================

# Esta funcao recebe a pergunta do usuario e executa o grafo de viagem.
# O thread_id identifica a conversa: o mesmo valor permite continuar uma
# conversa que ja foi salva pelo checkpointer no PostgreSQL.
def run_travel_agent(user_input: str, thread_id: str | None = None):
    # Quando thread_id for None ou uma string vazia, esta condicao sera
    # verdadeira. Nesse caso, precisamos criar uma conversa nova.
    if not thread_id:
        # uuid.uuid4() cria um identificador aleatorio e praticamente unico.
        # Exemplo: "123e4567-e89b-12d3-a456-426614174000".
        # .hex remove os hifens, deixando somente letras e numeros.
        # O prefixo "user_" deixa claro que esse identificador pertence a
        # uma conversa iniciada por um usuario.
        thread_id = f"user_{uuid.uuid4().hex}"

    # O LangGraph recebe config para saber qual conversa deve carregar.
    # "configurable" e o local reservado para configuracoes do checkpointer.
    config = {
        "configurable": {
            # Este thread_id sera usado para procurar ou criar o estado da
            # conversa no PostgreSQL.
            "thread_id": thread_id
        }
    }

    # invoke() inicia a execucao do grafo. O primeiro argumento e o estado
    # inicial enviado ao primeiro no do grafo. O segundo argumento e config,
    # que informa qual thread_id deve ser usado pelo checkpointer.
    result = travel_graph.invoke(
        {
            # HumanMessage representa a pergunta enviada pelo usuario.
            # Ela entra na lista messages para ficar registrada no historico.
            "messages": [
                HumanMessage(content=user_input)
            ],

            # user_query guarda a pergunta original para os agentes usarem.
            "user_query": user_input,

            # Os campos abaixo comecam vazios porque os agentes ainda nao
            # fizeram as buscas e nao criaram o roteiro.
            "flight_results": "",
            "hotel_results": "",
            "itinerary": "",

            # Comecamos o contador com zero. Cada chamada ao modelo sera
            # somada pelos agentes durante a execucao do grafo.
            "llm_calls": 0
        },
        config=config
    )

    # result contem o estado final devolvido pelo grafo. A chave "messages"
    # guarda uma lista; [-1] seleciona a ultima mensagem dessa lista.
    # O ultimo item deve ser a resposta final criada por final_agent.
    # .content extrai somente o texto daquela mensagem.
    final_answer = result["messages"][-1].content

    # A funcao devolve um dicionario para o FastAPI enviar ao usuario.
    # O thread_id volta para que o frontend possa usa-lo na proxima requisicao.
    return {
        "thread_id": thread_id,
        "answer": final_answer,

        # result.get(...) busca o valor no estado final. O segundo argumento,
        # por exemplo "", funciona como valor padrao caso a chave nao exista.
        "flight_results": result.get("flight_results", ""),
        "hotel_results": result.get("hotel_results", ""),
        "itinerary": result.get("itinerary", ""),
        "llm_calls": result.get("llm_calls", 0),
    }





