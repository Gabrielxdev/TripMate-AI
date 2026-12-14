from tavily import TavilyClient
import os 
from dotenv import load_dotenv  

load_dotenv()  # Carrega as variáveis de ambiente do arquivo .env

# O cliente encapsula a comunicação com a API da Tavily.
# A chave é obtida da variável TAVILY_API_KEY declarada no arquivo .env.
client = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))


def tavily_search(query):
    # ------------------------------------------------------------------
    # EXEMPLO DO QUE A TAVILY DEVOLVE (ilustrativo, com valores inventados)
    # Esta é a resposta bruta de client.search(), guardada em "response":
    #
    # {
    #     "query": "Best hotels for Plan a 5 days trip from Dhaka to Tokyo.",
    #     "follow_up_questions": None,
    #     "answer": None,
    #     "images": [],
    #     "results": [
    #         {
    #             "title": "Top Budget Hotels in Tokyo",
    #             "url": "https://exemplo.com/hoteis-toquio",
    #             "content": "Tokyo has many budget hotels near Shinjuku and Ueno stations...",
    #             "score": 0.87,
    #             "raw_content": None
    #         },
    #         { ... outros resultados com a mesma estrutura ... }
    #     ],
    #     "response_time": 1.4
    # }
    #
    # O codigo usa apenas "results" e, dentro de cada item, "title", "url"
    # e "content". O campo "score" existe, mas nao e lido aqui.
    #
    # Saida final desta funcao (uma string Markdown, nao o dicionario):
    #
    # 1. **Top Budget Hotels in Tokyo**
    #    https://exemplo.com/hoteis-toquio
    #    Tokyo has many budget hotels near Shinjuku and Ueno stations...
    #
    # Essa string e o que vai para hotel_results e, depois, para o LLM.
    # ------------------------------------------------------------------

    # Envia a pesquisa para a Tavily e solicita até cinco resultados.
    # response será um dicionário contendo, entre outros dados, a lista "results".
    response = client.search(
        query= query,
        max_results= 5
    )

    # Esta lista guardará apenas o texto formatado de cada resultado.
    # Depois, todos os itens serão unidos em uma única string de retorno.
    results = []

    # Percorre cada resultado encontrado pela API, um por vez.
    # enumerate inicia a contagem em 1 para exibir números amigáveis:
    # i = posição na lista (1, 2, 3...), r = dados do resultado atual.
    for i, r in enumerate(response["results"], 1):
        # r é um dicionário. get() evita um erro caso algum campo não exista.
        # "Unknown" será usado como título caso o resultado não tenha título.
        title   = r.get("title", "Unknown")
        # Usa uma string vazia como valor padrão caso a URL não exista.
        url     = r.get("url", "")
        # "content" contém o trecho de texto encontrado pela pesquisa.
        # strip() remove espaços vazios antes e depois do texto.
        snippet = r.get("content", "").strip()

        # Limita o trecho a 300 caracteres para não produzir uma resposta longa.
        if len(snippet) > 300:
            # 1. [:300] pega exatamente os primeiros 300 caracteres do texto.
            # 2. rsplit(" ", 1) divide esse texto a partir do último espaço.
            #    Exemplo: "São Paulo é linda" vira ["São Paulo é", "linda"].
            # 3. [0] pega somente a parte antes desse último espaço, evitando
            #    mostrar uma palavra cortada no final do trecho.
            # 4. + "..." informa que o texto original continuava depois.
           
            snippet = snippet[:300].rsplit(" ", 1)[0] + "..."  # 1 = dividir no máximo uma vez, começando pela direita.

        # Monta o texto final deste resultado em formato Markdown.
        # f"{i}" insere o número do resultado na string.
        results.append(f"{i}. **{title}**\n   {url}\n   {snippet}")

    # Une todos os resultados em uma única string.
    # "\n\n" cria uma linha vazia entre um resultado e o seguinte.
    # Cada item da lista results já representa um resultado completo.
    return "\n\n".join(results)