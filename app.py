# ============================================================================
# app.py: a "porta de entrada" do site.
# ============================================================================
#
# Este arquivo NAO planeja viagens. Ele so recebe pedidos do navegador,
# repassa para o backend.py e devolve a resposta.
#
# Visao geral (de cima para baixo):
#   1. imports: pegam as ferramentas que vamos usar
#   2. app = FastAPI(...): cria o "servidor" da aplicacao
#   3. rotas: cada uma responde a um endereco (ex.: "/", "/api/travel")
#
# Vocabulario rapido:
#   - rota: um endereco (ex.: /api/travel) + um metodo (GET ou POST)
#   - GET: "me entregue algo" (ex.: abrir a pagina)
#   - POST: "aqui esta um dado, processe" (ex.: enviar o pedido de viagem)
#   - JSON: texto organizado em chave e valor, que o Python le como dicionario

from pathlib import Path
import traceback
import uvicorn

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from backend import run_travel_agent

# Caminho da pasta onde este arquivo esta. Exemplo: "C:/.../Multi-Agent AI System".
# Usar esse caminho evita erro quando o site e iniciado de outra pasta.
BASE_DIR = Path(__file__).resolve().parent

# ============================================================================
# 1. O objeto app
# ============================================================================
# FastAPI(...) cria a aplicacao. Pense nela como uma recepcao: ela conhece
# todas as rotas e decide para onde vai cada pedido.
#
# Os campos title, description e version aparecem na documentacao automatica
# em /docs. Exemplo: http://127.0.0.1:8000/docs
app = FastAPI(
    title="TripMate AI",
    description="LangGraph Multi-Agent Travel Planner with FastAPI Frontend",
    version="1.0.0"
    )

# ----------------------------------------------------------------------------
# app.mount(): entrega arquivos prontos (CSS, JS, imagens)
# ----------------------------------------------------------------------------
# Traduzindo: "quando alguem pedir um endereco que COMECA com /static,
# procure o arquivo dentro da pasta static do projeto".
#
# Exemplos:
#   http://127.0.0.1:8000/static/style.css  -> arquivo static/style.css
#   http://127.0.0.1:8000/static/script.js  -> arquivo static/script.js
#
# /static e so o nome do endereco; a pasta real e BASE_DIR / "static".
app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static"
)

# ----------------------------------------------------------------------------
# Jinja2Templates: monta paginas HTML com dados do Python
# ----------------------------------------------------------------------------
# Um template e um HTML com espacos marcados para receber dados. Exemplo:
#   <h1>Ola, {{ nome }}</h1>  com nome="Ana"  ->  <h1>Ola, Ana</h1>
#
# Aqui, templates procura os arquivos HTML na pasta templates/.
# Neste projeto usamos so o index.html, que nao recebe dados dinamicos.
templates = Jinja2Templates(directory=BASE_DIR / "templates")


# ============================================================================
# 2. O formato do pedido
# ============================================================================
# BaseModel (do Pydantic) define o formato que o pedido deve ter.
# O FastAPI usa esta classe para CONFERIR o JSON que chega do navegador.
#
# Exemplo de pedido aceito:
#   {"message": "Plan a 5 days trip from Dhaka to Tokyo."}
#   {"message": "Plan a 5 days trip from Dhaka to Tokyo.", "thread_id": "user_abc"}
#
# Exemplo de pedido recusado (faltou "message"):
#   {"thread_id": "user_abc"}      -> o FastAPI responde 422 sem chamar o backend
class TravelRequest(BaseModel):
    # Campo obrigatorio. Precisa ser texto (str).
    # {"message": 123} tambem e recusado, porque 123 nao e texto.
    message: str

    # Campo opcional. Identifica a conversa.
    #   - str: continua uma conversa ja existente
    #   - None (padrao): o backend cria uma conversa nova
    # "str | None" significa "texto ou nada".
    thread_id: str | None = None


# ============================================================================
# 3. Rota GET "/": entrega a pagina inicial
# ============================================================================
# @app.get("/") liga o endereco "/" a funcao logo abaixo.
#
# Fluxo quando alguem abre http://127.0.0.1:8000/:
#   navegador faz GET /
#     -> FastAPI acha a rota "/"
#     -> executa read_root(request)
#     -> read_root devolve o index.html
#     -> navegador desenha a pagina
#
# response_class=HTMLResponse avisa que a resposta e uma pagina HTML,
# e nao um JSON.
@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    # request: objeto que o FastAPI preenche sozinho com os dados da requisicao
    # (endereco, cabecalhos, navegador de origem). Voce nao precisa cria-lo.
    #
    # TemplateResponse procura "index.html" dentro de templates/ e o envia.
    # context={} significa: nenhum dado extra para a pagina.
    return templates.TemplateResponse(request=request, name="index.html", context={})


# ============================================================================
# 4. Rota POST "/api/travel": o coracao da aplicacao
# ============================================================================
# Esta e a rota que o botao "Generate Plan" chama.
#
# Exemplo completo, do clique ao resultado:
#   1. usuario digita "Plan a 5 days trip from Dhaka to Tokyo." e clica no botao
#   2. o script.js envia:  POST /api/travel  com  {"message": "Plan a 5 days ..."}
#   3. o FastAPI confere o formato com TravelRequest
#   4. travel_planner chama run_travel_agent (backend.py), que roda o grafo
#   5. travel_planner devolve JSON com "success": true e a resposta
#
# Por que POST e nao GET? Porque estamos ENVIANDO um dado para ser processado.
@app.post("/api/travel")
# async: a funcao pode esperar operacoes sem travar o servidor inteiro.
# OBS.: run_travel_agent e sincrona (bloqueia). Ver o ponto de atencao no roteiro.
async def travel_planner(request_data: TravelRequest):
    # try/except: rede de seguranca. Se algo der errado aqui dentro, o codigo
    # pula para o except e devolve um erro organizado, em vez de derrubar o site.
    try:
        # request_data.message e o texto que veio do navegador.
        # strip() tira espacos do inicio e do fim.
        #   "   Oi   "  ->  "Oi"
        #   "   "       ->  ""   (so espacos: sera tratado como vazio)
        user_message = request_data.message.strip()

        # Mensagem vazia nao tem o que planejar, entao recusamos com erro 400
        # (400 = "o pedido esta errado").
        # Exemplo: {"message": "   "} vira "" e cai aqui.
        if not user_message:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "error": "Message cannot be empty."
                }
            )

        # Ponte entre o site e o backend.
        # user_input: o texto limpo do pedido.
        # thread_id: None cria conversa nova; um valor existente continua a conversa.
        result = run_travel_agent(
            user_input=user_message,
            thread_id=request_data.thread_id
        )

        # Sucesso: devolvemos um JSON que o script.js sabe ler.
        # "answer" e o texto final; os demais campos sao os resultados intermediarios.
        # Exemplo do JSON devolvido:
        #   {
        #     "success": true,
        #     "thread_id": "user_3f9a...",
        #     "answer": "## Trip Summary ...",
        #     "flight_results": "Live flights from DAC to NRT ...",
        #     "hotel_results": "1. **Top Budget Hotels in Tokyo** ...",
        #     "itinerary": "Day 1: ...",
        #     "llm_calls": 4
        #   }
        return JSONResponse(
            content={
                "success": True,
                "thread_id": result["thread_id"],
                "answer": result["answer"],
                "flight_results": result["flight_results"],
                "hotel_results": result["hotel_results"],
                "itinerary": result["itinerary"],
                "llm_calls": result["llm_calls"],
            }
        )

    # Caiu aqui: alguma linha do try gerou uma excecao (erro).
    # "as e" guarda o erro na variavel e, para ser usado abaixo.
    except Exception as e:
        # print mostra uma linha no terminal, para voce ver o erro enquanto testa.
        print("ERROR:", e)
        # traceback.print_exc() mostra o caminho completo do erro, com o arquivo
        # e a linha que causou o problema. E o melhor amigo para depurar.
        traceback.print_exc()

        # 500 = "erro interno do servidor". Nao e culpa do usuario.
        # str(e) transforma o erro em texto para caber no JSON.
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "error": str(e)
            }
        )


# ============================================================================
# 5. Rota GET "/health": verifica se o servidor esta vivo
# ============================================================================
# Nao chama agentes nem o banco. So responde "estou funcionando".
# Util para monitores automaticos e para testar rapido no navegador.
#
# Exemplo: abra http://127.0.0.1:8000/health e veja:
#   {"status": "ok", "message": "AI Travel Planner API is running"}
@app.get("/health")
async def health_check():
    # Um dicionario Python. O FastAPI converte automaticamente para JSON.
    return {
        "status": "ok",
        "message": "AI Travel Planner API is running"
    }


# ============================================================================
# 6. Rota GET "/favicon.ico": evita erro no navegador
# ============================================================================
# O navegador pede automaticamente /favicon.ico (o icone da aba).
# Como nao existe esse arquivo, sem esta rota apareceria erro 404 nos logs.
# Aqui devolvemos um JSON vazio so para responder algo.
@app.get("/favicon.ico")
async def favicon():
    return JSONResponse(content={})


# ============================================================================
# 7. Ligando o servidor
# ============================================================================
# Este bloco so roda quando voce executa "python app.py" diretamente.
# Quando o Uvicorn carrega o app por outro caminho, ele NAO roda.
#
# Resumo do que acontece por tras da cena:
#   navegador -> Uvicorn (recebe o HTTP) -> FastAPI (escolhe a rota)
#             -> funcao Python (processa) -> Uvicorn (devolve a resposta)
if __name__ == "__main__":
    # uvicorn.run inicia o servidor web (o programa que escuta a porta).
    uvicorn.run(
        # "app:app" = arquivo app.py, objeto chamado app.
        "app:app",
        # 127.0.0.1 = so a sua maquina consegue acessar.
        host="127.0.0.1",
        # Porta 8000: o endereco final fica http://127.0.0.1:8000
        port=8000,
        # reload=True reinicia o servidor sozinho quando voce salva um arquivo.
        # Otimo para desenvolver, nao usar em producao.
        reload=True
    )
