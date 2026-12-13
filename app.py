from pathlib import Path
import traceback
import uvicorn

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from backend import run_travel_agent

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(
    title="TripMate AI",
    description="LangGraph Multi-Agent Travel Planner with FastAPI Frontend",
    version="1.0.0"
    )

#faz o FastAPI disponibilizar arquivos estáticos, como CSS, JavaScript e imagens.
#mount() adiciona uma área da aplicação responsável por servir arquivos.

#/static é o caminho da URL que será usado para acessar os arquivos estáticos.

#“Quando alguém acessar uma URL que começa com /static,
# procure o arquivo dentro da pasta static do projeto.”
app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static"
)

#Essa linha cria um objeto responsável por encontrar e renderizar arquivos HTML usando o Jinja2.
#É a classe do FastAPI usada para trabalhar com templates Jinja2.
#Um template é um arquivo HTML que pode receber dados do Python. ex: <h1>Olá, {{ nome }}</h1>

#“Crie um objeto chamado templates que procure arquivos HTML na pasta templates do projeto.”
templates = Jinja2Templates(directory=BASE_DIR / "templates")


# BaseModel pertence ao Pydantic. Ela transforma esta classe em um modelo
# de dados: o FastAPI usa esse modelo para validar e organizar os dados
# recebidos nas requisicoes.
class TravelRequest(BaseModel):
    # message deve ser uma string. O FastAPI rejeita uma requisicao que
    # nao enviar esse campo ou enviar outro tipo de dado.
    message: str

    # thread_id identifica a conversa. str significa texto; | None indica
    # que o campo pode receber None. O valor padrao None faz o campo ser
    # opcional, ou seja, o usuario nao precisa envia-lo.
    thread_id: str | None = None


# @app.get("/") registra uma rota GET no FastAPI.
# O caminho "/" representa a pagina inicial do site, como:
# http://localhost:8000/
# response_class=HTMLResponse informa que a resposta sera um documento HTML.

#Quando alguém acessa: http://localhost:8000/
#o FastAPI executa: read_root(request)
#A função então retorna o template:return templates.TemplateResponse(
 #   "index.html",
 #   {"request": request}
#)

#Usuário acessa /
 #      ↓
#FastAPI encontra @app.get("/")
#      ↓
#FastAPI executa read_root(request)
#       ↓
#read_root retorna index.html
#       ↓
#Navegador mostra a página

#Crie uma função assíncrona chamada read_root, que recebe automaticamente o
# objeto Request contendo os dados da requisição HTTP feita pelo navegador.”
@app.get("/", response_class=HTMLResponse)
# async indica que esta funcao pode aguardar operacoes sem bloquear todo
# o servidor. O FastAPI consegue executar outras requisicoes ao mesmo tempo.

#define a função que será executada quando o usuário acessar a página inicial.
async def read_root(request: Request): #“Função responsável por ler e mostrar a página inicial.”
    # request contem informacoes da requisicao HTTP atual, como URL, headers
    # e dados enviados pelo navegador. 
    
    # O Jinja2 precisa desse objeto para
    # montar a resposta do template corretamente.
    # TemplateResponse procura "index.html" na pasta templates e o transforma
    # em uma resposta HTML. {"request": request} envia a requisicao ao template.
    return templates.TemplateResponse(request=request, name="index.html", context={})



# @app.post("/api/travel") registra uma rota que recebe dados enviados pelo
# frontend. POST e usado aqui porque o usuario esta enviando uma mensagem.
@app.post("/api/travel")
# async permite que o servidor FastAPI continue atendendo outras requisicoes
# enquanto esta funcao aguarda o processamento do agente.
async def travel_planner(request_data: TravelRequest):
    # try inicia uma area protegida. Se qualquer linha abaixo gerar uma excecao,
    # o codigo pula para o bloco except e devolve uma resposta de erro.
    try:
        # request_data foi criado a partir do modelo TravelRequest. message
        # contem o texto enviado pelo frontend. strip() remove espacos vazios
        # do inicio e do fim, evitando que uma mensagem so com espacos passe.
        user_message = request_data.message.strip()

        # Se depois de strip() nao houver texto, a mensagem esta vazia.
        if not user_message:
            # JSONResponse devolve dados em formato JSON. status_code=400
            # informa ao frontend que os dados enviados sao invalidos.
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "error": "Message cannot be empty."
                }
            )

        # Chama a funcao do backend que executa o grafo de agentes.
        # user_input recebe a mensagem limpa; thread_id identifica a conversa
        # e permite que o checkpointer carregue o historico correspondente.
        result = run_travel_agent(
            user_input=user_message,
            thread_id=request_data.thread_id
        )

        # Se run_travel_agent() terminar sem erro, devolvemos o resultado
        # ao frontend em JSON. success=True informa que a operacao funcionou.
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

    # except recebe uma excecao que aconteceu dentro do bloco try.
    # "as e" guarda o objeto da excecao na variavel e para podermos usa-lo.
    except Exception as e:
        # print mostra uma mensagem curta no terminal para facilitar o debug.
        print("ERROR:", e)
        # traceback.print_exc() mostra o caminho completo do erro, incluindo
        # a linha que o causou. Isso ajuda a descobrir o problema.
        traceback.print_exc()

        # status_code=500 informa ao frontend que aconteceu um erro interno
        # no servidor. str(e) transforma a excecao em texto para o JSON.
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "error": str(e)
            }
        )


# @app.get("/health") registra uma rota usada para verificar se a API esta
# funcionando. Ela nao executa agentes nem usa o banco de dados.
#Navegador acessa /health
#          ↓
#FastAPI encontra a rota @app.get("/health")
#          ↓
#FastAPI executa health_check()
#          ↓
#A função devolve um dicionário
#          ↓
#FastAPI transforma o dicionário em JSON
#          ↓
#O navegador recebe a resposta
@app.get("/health")
# health_check() sera chamada quando o frontend ou um monitor acessar
# http://localhost:8000/health.
async def health_check():
    # O FastAPI transforma automaticamente este dicionario em JSON.
    return {
        "status": "ok",
        "message": "AI Travel Planner API is running"
    }


# Esta rota responde ao navegador quando ele tenta buscar /favicon.ico.
# O favicon e o pequeno icone mostrado na aba do navegador.
@app.get("/favicon.ico")
async def favicon():
    # Devolve um JSON vazio, evitando que o navegador receba um erro 404
    # quando nao existe um arquivo favicon.ico real.
    return JSONResponse(content={})


# Este bloco sera executado somente quando app.py for iniciado diretamente
# com "python app.py". Ele nao sera executado quando app.py for importado
# por outro arquivo, como quando o Uvicorn inicia o aplicativo.
if __name__ == "__main__":

#    Navegador
#   ↓
#Uvicorn: recebe a requisição HTTP
##   ↓
#FastAPI: decide qual rota executar
#   ↓
#Função Python: processa a requisição
#   ↓
#Uvicorn: envia a resposta ao navegador


    # uvicorn.run() inicia o servidor web que recebe as requisicoes HTTP.
    uvicorn.run(
        # "app:app" significa: abra o arquivo app.py e use o objeto app
        # criado nele como aplicacao FastAPI.
        "app:app",
        # host="127.0.0.1" permite acessos somente pela maquina local.
        host="127.0.0.1",
        # port=8000 define a porta usada pela aplicacao.
        port=8000,
        # reload=True reinicia o servidor automaticamente quando o codigo
        # mudar. Isso e util durante o desenvolvimento.
        reload=True
    )