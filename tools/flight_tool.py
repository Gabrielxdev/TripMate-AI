# Permite acessar configuracoes do sistema, incluindo variaveis de ambiente.
import os 
# Ajuda a encontrar e trabalhar com padroes em textos usando expressoes regulares.
import re
# Fornece certificados confiaveis usados por bibliotecas HTTPS para verificar conexoes seguras.
import certifi
# Disponibiliza uma base local de dados sobre aeroportos, como codigo IATA e localizacao.
import airportsdata
# Disponibiliza dados padronizados sobre paises, como nome, codigo e informacoes relacionadas.
import pycountry
import requests
# Carrega variaveis de configuracao definidas em um arquivo .env.
from dotenv import load_dotenv 

load_dotenv()  # Lê o arquivo .env e disponibiliza seus valores como variaveis de ambiente.




#Esse trecho configura onde algumas bibliotecas devem procurar os certificados 
#confiáveis ao acessar sites por HTTPS. É útil quando o código consulta uma API de
#voos: o certificado do site é verificado para confirmar que a conexão é segura.


# certifi.where() retorna o caminho do arquivo que contem certificados confiaveis.
# Esta variavel de ambiente indica a bibliotecas SSL onde encontrar esse arquivo
# para conferir se os certificados de sites HTTPS sao validos.
os.environ["SSL_CERT_FILE"] = certifi.where()
# requests e algumas bibliotecas que usam requests consultam esta variavel
# para localizar o arquivo de certificados ao fazer requisicoes HTTPS seguras.
os.environ["REQUESTS_CA_BUNDLE"] = certifi.where()

# Lê a chave da AviationStack carregada do .env; sem ela, a consulta à API não pode ser autenticada.
API_KEY = os.getenv("AVIATIONSTACK_API_KEY")

# Origem usada quando o pedido menciona só um destino; "DAC" é o padrão.
DEFAULT_ORIGIN_IATA = os.getenv("DEFAULT_ORIGIN_IATA", "DAC")

# Endpoint HTTPS usado para consultar os voos na AviationStack.
BASE_URL = "https://api.aviationstack.com/v1/flights"

# Carrega os aeroportos identificados por códigos IATA (como GRU) para consulta no código.
AIRPORTS = airportsdata.load("IATA")

# Relaciona nomes e apelidos que podem ser digitados com o codigo ISO de 2 letras do pais.
# A chave e a forma alternativa; o valor e o codigo padronizado (por exemplo, "uk" -> "GB").
# Alguns apelidos indicam uma regiao ou cidade associada ao pais, como "dubai" -> "AE".
COUNTRY_ALIASES = {
    "usa": "US",
    "u.s.a": "US",
    "u.s.": "US",
    "america": "US",
    "united states": "US",
    "uk": "GB",
    "u.k.": "GB",
    "britain": "GB",
    "england": "GB",
    "uae": "AE",
    "dubai": "AE",
    "south korea": "KR",
    "korea": "KR",
    "russia": "RU",
    "vietnam": "VN",
    "bangladesh": "BD",
    "india": "IN",
    "japan": "JP",
    "china": "CN",
    "singapore": "SG",
    "malaysia": "MY",
    "thailand": "TH",
    "indonesia": "ID",
    "nepal": "NP",
    "qatar": "QA",
    "saudi arabia": "SA",
    "turkey": "TR",
    "canada": "CA",
    "australia": "AU",
    "germany": "DE",
    "france": "FR",
    "italy": "IT",
    "spain": "ES",
}

# Define um aeroporto IATA preferencial por país para que buscas amplas tenham um resultado previsível.
# Cada chave é um código de país ISO de duas letras e cada valor é um código IATA de aeroporto.
COUNTRY_MAIN_AIRPORT = {
    "BD": "DAC",
    "IN": "DEL",
    "JP": "NRT",
    "US": "JFK",
    "GB": "LHR",
    "AE": "DXB",
    "SG": "SIN",
    "MY": "KUL",
    "TH": "BKK",
    "ID": "CGK",
    "CN": "PEK",
    "KR": "ICN",
    "NP": "KTM",
    "QA": "DOH",
    "SA": "JED",
    "TR": "IST",
    "CA": "YYZ",
    "AU": "SYD",
    "DE": "FRA",
    "FR": "CDG",
    "IT": "FCO",
    "ES": "MAD",
}




# Faz o mesmo mapeamento para cidades conhecidas, antes de recorrer à busca aproximada na base de aeroportos.
# Cada chave é uma cidade já normalizada e cada valor é o aeroporto IATA escolhido para ela.
CITY_MAIN_AIRPORT = {
    "dhaka": "DAC",
    "delhi": "DEL",
    "new delhi": "DEL",
    "mumbai": "BOM",
    "kolkata": "CCU",
    "chennai": "MAA",
    "bangalore": "BLR",
    "bengaluru": "BLR",
    "tokyo": "NRT",
    "osaka": "KIX",
    "kyoto": "KIX",
    "new york": "JFK",
    "london": "LHR",
    "dubai": "DXB",
    "singapore": "SIN",
    "kuala lumpur": "KUL",
    "bangkok": "BKK",
    "doha": "DOH",
    "istanbul": "IST",
    "toronto": "YYZ",
    "sydney": "SYD",
    "paris": "CDG",
    "rome": "FCO",
    "madrid": "MAD",
    "frankfurt": "FRA",
}


def clean_text(text: str) -> str:
    # Deixa tudo em minusculas e remove espacos extras do inicio e do fim.
    text = text.lower().strip()

    # Troca por espaco qualquer caractere que nao seja letra sem acento (a-z),
    # numero (0-9) ou espaco (\s). Dentro de [], ^ significa "exceto".
    text = re.sub(r"[^a-z0-9\s]", " ", text)

    # \s representa espaco em branco e + significa "um ou mais":
    # assim, varios espacos seguidos viram apenas um.
    text = re.sub(r"\s+", " ", text)

    # Palavras comuns que nao ajudam a identificar o destino ou pedido do usuario.
    stop_words = [
        "flight", "flights", "ticket", "tickets", "trip", "travel",
        "plan", "complete", "days", "day", "including", "hotel",
        "hotels", "sightseeing", "under", "budget", "info", "information"
    ]

    # Separa o texto em palavras e descarta as que estao na lista acima.
    words = [w for w in text.split() if w not in stop_words]

    # Junta as palavras com um espaco. strip() remove espacos nas pontas,
    # embora split() normalmente ja evite que eles aparecam aqui.
    return " ".join(words).strip()

# Converte um nome de pais ou um texto que contenha esse nome para o codigo ISO de 2 letras.
def country_name_to_code(text: str):
    # Padroniza o texto antes das buscas (minusculas, pontuacao e palavras comuns removidas).
    text = clean_text(text)

    # Primeiro tenta encontrar o texto inteiro entre os apelidos conhecidos.
    #verifica se o texto inteiro é uma chave do dicionário.
    # Se text for "uk", retorna o valor associado: "GB".
    if text in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[text]

    try:
        # pycountry procura o pais pelo nome, apelido ou codigo e retorna seu registro.
        #Então o fluxo é: "Japan" → registro do Japão → "JP". Se nenhum país corresponder 
        #ao texto, a busca gera um erro que o except logo abaixo trata.
        #country é como uma ficha com vários dados do país. 
        country = pycountry.countries.lookup(text)
        # alpha_2 e o codigo ISO de duas letras, por exemplo "BR" para Brasil.
        #country = Country(alpha_2="JP", alpha_3="JPN", name="Japan", ...)
        return country.alpha_2
    except LookupError:
        # Se a busca exata falhar, continua tentando encontrar o pais dentro da frase.
        pass

    # Procura o nome oficial de cada pais como parte do texto, mesmo que haja outras palavras.
    for country in pycountry.countries:
        # Prepara o nome oficial em minusculas para comparar com o texto ja normalizado.
        country_name = country.name.lower()
        if country_name in text:
            return country.alpha_2

    # Se nao encontrou o nome oficial, procura apelidos conhecidos dentro do texto.
    for alias, code in COUNTRY_ALIASES.items():
        if alias in text:
            return code

    # Retorna None quando nao reconhece nenhum pais ou apelido no texto.
    return None


def airport_country_matches(airport: dict, country_code: str) -> bool:
    # ------------------------------------------------------------------
    # O QUE A FUNCAO FAZ
    # Responde "este aeroporto fica no pais que estou procurando?".
    # Ela devolve True (sim) ou False (nao).
    #
    # Parametros:
    #   airport      -> um dicionario com os dados de UM aeroporto,
    #                   vindo da base airportsdata. Ex.:
    #                   {"iata": "GRU", "country": "BR", "city": "Sao Paulo", ...}
    #   country_code -> o codigo ISO de 2 letras do pais procurado. Ex.: "BR"
    #
    # Exemplo de uso:
    #   airport_country_matches({"country": "BR"}, "BR")   -> True
    #   airport_country_matches({"country": "US"}, "BR")   -> False
    # ------------------------------------------------------------------

    # PASSO 1: pegar o pais do aeroporto e padroniza-lo.
    # airport.get("country", "") le o campo "country". Se o campo nao existir,
    # devolve "" em vez de dar erro (um KeyError, por exemplo).
    # str(...) garante que o valor e texto.
    # .upper() passa para maiusculas: "br" vira "BR".
    # .strip() remove espacos extras no inicio e no fim: " BR " vira "BR".
    #
    # Exemplos do valor de airport_country:
    #   {"country": "br"}      -> "BR"
    #   {"country": " BR "}    -> "BR"
    #   {"country": "Brazil"}  -> "BRAZIL"
    #   {}                     -> ""   (campo ausente)
    airport_country = str(airport.get("country", "")).upper().strip()

    # PASSO 2: comparar os codigos diretamente. Caminho mais rapido.
    # Se o codigo do aeroporto for igual ao codigo procurado, ja e uma resposta.
    #   "BR" == "BR"  -> True, a funcao para aqui e devolve True
    #   "US" == "BR"  -> False, segue para o passo 3
    if airport_country == country_code:
        return True

    # PASSO 3: caso o campo traga o NOME do pais em vez do codigo.
    # Algumas fontes escrevem "Brazil" em vez de "BR". Para comparar, precisamos
    # descobrir o nome do pais procurado. Isso e feito com a biblioteca pycountry.
    #
    # pycountry.countries.get(alpha_2="BR") devolve um registro com dados do Brasil:
    #   country.name    -> "Brazil"
    #   country.alpha_2 -> "BR"
    #
    # O try/except protege o programa: se a consulta falhar (codigo invalido,
    # problema na biblioteca etc.), o erro e ignorado e a funcao segue para o
    # return False no final.
    try:
        country = pycountry.countries.get(alpha_2=country_code)

        # Comparamos os nomes em minusculas, para nao depender de maiusculas.
        #   airport_country = "BRAZIL"  ->  .lower() -> "brazil"
        #   country.name    = "Brazil"  ->  .lower() -> "brazil"
        #   "brazil" == "brazil"        -> True, a funcao devolve True
        #
        # O "if country and ..." evita erro quando o pais nao existe: se get()
        # devolver None, a parte depois do "and" nao e executada.
        if country and airport_country.lower() == country.name.lower():
            return True
    except Exception:
        # Qualquer erro da consulta cai aqui. Nao interrompe a busca de voos.
        pass

    # PASSO 4: nenhuma comparacao deu certo, entao o aeroporto nao e do pais.
    # Exemplos que chegam aqui:
    #   {"country": "US"}  procurando "BR"  -> codigos diferentes, nomes diferentes
    #   {}                 procurando "BR"  -> campo vazio, nao corresponde a nada
    return False


def get_best_airport_for_country(country_code: str):
    # Tenta primeiro o aeroporto preferido definido para o pais.
    # Ex.: para "US", o dicionario indica "JFK".
    preferred = COUNTRY_MAIN_AIRPORT.get(country_code)

    # Se existe um preferido e ele esta na base, devolve seu codigo sem fazer outra busca.
    if preferred and preferred in AIRPORTS:
        return preferred

    # Se nao ha aeroporto preferido valido, guarda aqui os aeroportos encontrados
    # como pares (pontuacao, codigo IATA), por exemplo (55, "GRU").
    candidates = []

    # Examina cada aeroporto da base: iata e o codigo (ex.: "GRU"),
    # airport contem os dados desse aeroporto (nome, cidade e pais).
    for iata, airport in AIRPORTS.items():
        # Ignora registros que nao tenham codigo IATA.
        if not iata:
            continue

        # Continua apenas se o pais do aeroporto corresponder ao pais solicitado.
        if airport_country_matches(airport, country_code):
            # Guarda nome e cidade em minusculas para comparar sem diferenciar maiusculas.
            name = str(airport.get("name", "")).lower()
            city = str(airport.get("city", "")).lower()

            # Cada aeroporto comeca com pontuacao zero; algumas caracteristicas somam pontos.
            score = 0

            # Nomes com "international" ganham 50 pontos.
            if "international" in name:
                score += 50
            # Nomes com "intl" (abreviacao de international) ganham mais 40 pontos.
            if "intl" in name:
                score += 40
            # Nomes com "capital" ganham 20 pontos.
            if "capital" in name:
                score += 20
            # Ter uma cidade informada soma 5 pontos.
            if city:
                score += 5

            # Exemplo: "GRU", nome com "international" e cidade informada -> (55, "GRU").
            candidates.append((score, iata))

    # Se nenhum aeroporto do pais foi encontrado, nao ha codigo para retornar.
    if not candidates:
        return None

    # Ordena da maior pontuacao para a menor; em empate, tambem ordena o codigo IATA
    # em ordem decrescente. Assim, o primeiro item e o melhor segundo essa regra.
    candidates.sort(reverse=True)
    # Retorna apenas o codigo IATA do primeiro colocado, nao a pontuacao.
    return candidates[0][1]


def resolve_location_to_iata(location: str): 
        # Converte uma entrada como "GRU", "London" ou "Brazil" em um código IATA.
        # Se não conseguir identificar a localização, a função retorna None.
        # Sem localização não há nada para procurar.
        if not location:
            return None

        # Remove espaços apenas do começo e do fim; por exemplo, " GRU " vira "GRU".
        raw_location = location.strip()

        # Verifica se a entrada inteira tem exatamente três letras, como "GRU".
        if re.fullmatch(r"[A-Za-z]{3}", raw_location):
            # Padroniza o código em maiúsculas, então "gru" também vira "GRU".
            code = raw_location.upper()
            # Só aceita o código se ele existir na base de aeroportos.
            if code in AIRPORTS:
                return code

        # Limpa a entrada para facilitar comparações com nomes de cidades e países.
        # Exemplo: remove pontuação e palavras comuns usando a função clean_text.
        location_clean = clean_text(raw_location)

        # Se a limpeza não deixou nenhum texto, não há localização para pesquisar.
        if not location_clean:
            return None

        # Tenta primeiro o aeroporto preferido já definido para cidades conhecidas.
        # Exemplo: "london" pode retornar o código "LHR".
        if location_clean in CITY_MAIN_AIRPORT:
            return CITY_MAIN_AIRPORT[location_clean]

        # Se não for uma cidade conhecida, tenta interpretar a entrada como um país.
        country_code = country_name_to_code(location_clean)
        if country_code:
            # Procura o aeroporto preferido desse país ou escolhe um pela pontuação.
            airport = get_best_airport_for_country(country_code)
            if airport:
                return airport

        # Como última tentativa, procura correspondências entre a entrada e os aeroportos.
        city_matches = []

        # Percorre todos os aeroportos; iata é o código e airport contém seus dados.
        for iata, airport in AIRPORTS.items():
            # Obtém cidade e nome do aeroporto como texto minúsculo, sem espaços nas pontas.
            city = str(airport.get("city", "")).lower().strip()
            name = str(airport.get("name", "")).lower().strip()

            # Cada aeroporto começa com zero pontos; os critérios abaixo somam pontos.
            score = 0

            # Cidade igual à entrada recebe 100 pontos; correspondência parcial recebe 70.
            # Exemplo: "paris" combina exatamente com uma cidade chamada "Paris".
            if city == location_clean:
                score += 100
            elif location_clean in city:
                score += 70

            # Se o texto da entrada aparece no nome do aeroporto, soma 50 pontos.
            if location_clean in name:
                score += 50

            # Aeroportos cujo nome contém "international" recebem mais 10 pontos.
            if "international" in name:
                score += 10

            # Só guarda aeroportos que tiveram ao menos uma correspondência.
            if score > 0:
                # Guarda o par (pontuação, código), por exemplo (110, "CDG").
                city_matches.append((score, iata))

        # Se encontrou opções, ordena da maior pontuação para a menor.
        if city_matches:
            city_matches.sort(reverse=True)
            # Retorna o código IATA da opção com maior pontuação.
            return city_matches[0][1]
        # Nenhuma cidade ou aeroporto correspondeu à entrada.
        return None


def find_location_mentions(query: str):
    """
    Finds country or city names inside a natural language query.
    """

    # Torna a consulta insensível a maiúsculas/minúsculas para as buscas por nomes.
    q = query.lower()
    # ------------------------------------------------------------------
    # ideia geral: 'mentions' é uma lista de anotações.
    # Cada vez que um nome de lugar aparece na consulta, uma anotação
    # (o nome encontrado) é adicionada nela. Ao final, 'unique_mentions'
    # é uma cópia dessa lista sem nomes repetidos.
    #
    # Exemplo de consulta: "Trip from Bangladesh to Japan"
    #   Depois dos três laços abaixo, 'mentions' pode ficar assim:
    #   ['bangladesh', 'japan', 'bangladesh', 'japan']
    #   O nome aparece duas vezes porque ele é encontrado por dois caminhos
    #   diferentes (veja a explicação mais abaixo).
    # ------------------------------------------------------------------
    mentions = []

    # Procura cada alias de país como palavra completa, evitando casar dentro de outra palavra.
    for alias in COUNTRY_ALIASES:
        #Essa condição verifica se o alias aparece em q como uma palavra 
        #completa. Por exemplo, para alias = "uk", o padrão fica:

        #r"\buk\b"
        #re.search(...) procura o padrão em q.
        #\b marca uma fronteira de palavra. apenas exige que ali comece ou termine uma palavra.
        #"voo para uk" → encontra uk, pois há um limite antes e depois.
        #"ukulele" → não encontra uk, pois o k está seguido por outra letra; não é o fim da palavra.


        #re.escape(alias) protege caracteres especiais
        if re.search(rf"\b{re.escape(alias)}\b", q):
            # Guarda o alias encontrado para convertê-lo em IATA posteriormente.
            mentions.append(alias)

    # Também procura os nomes oficiais de países fornecidos pelo pycountry.
    for country in pycountry.countries:
        # Prepara o nome oficial em minúsculas para comparar com a consulta normalizada.
        name = country.name.lower()
        # Ignora nomes muito curtos, que poderiam coincidir acidentalmente com texto comum.
        if len(name) >= 4 and re.search(rf"\b{re.escape(name)}\b", q):
            # Salva o país encontrado para a etapa que resolve a rota.
            mentions.append(name)

    # Procura também as cidades que possuem um aeroporto preferencial configurado.
    for city in CITY_MAIN_AIRPORT:
        if re.search(rf"\b{re.escape(city)}\b", q):
            # Salva a cidade encontrada.
            mentions.append(city)

    # ------------------------------------------------------------------
    # POR QUE 'unique_mentions' EXISTE
    # Um mesmo nome pode ser encontrado por mais de um laço acima.
    # Exemplos reais:
    #   - "bangladesh" está em COUNTRY_ALIASES E é o nome oficial do pycountry;
    #   - "dubai" está em COUNTRY_ALIASES (apelido de AE) E em CITY_MAIN_AIRPORT.
    # Sem a limpeza, "Trip to Dubai" geraria ['dubai', 'dubai'].
    #
    # Isso importa porque parse_route usa a LISTA NA ORDEM:
    #   mentions[0] vira origem e mentions[1] vira destino.
    # Com ['dubai', 'dubai'], a origem e o destino seriam o mesmo lugar.
    #
    # COMO O FILTRO FUNCIONA (linha por linha, com 'mentions' = ['dubai', 'dubai']):
    #   unique_mentions começa vazia: []
    #   1ª volta, item = 'dubai': 'dubai' não está em [] -> adiciona -> ['dubai']
    #   2ª volta, item = 'dubai': 'dubai' já está em ['dubai'] -> não adiciona
    #   resultado: ['dubai']
    #
    # A ordem é preservada: a primeira ocorrência fica no lugar dela.
    #   ['japan', 'bangladesh', 'japan']  ->  ['japan', 'bangladesh']
    # ------------------------------------------------------------------
    unique_mentions = []
    for item in mentions:
        # Só adiciona se o nome ainda não estiver na lista de únicos.
        # 'not in' faz essa checagem: procura o item dentro da lista.
        if item not in unique_mentions:
            unique_mentions.append(item)

    # Devolve os locais únicos, na ordem em que apareceram na consulta.
    # Exemplo: "Paris and Rome" -> ['paris', 'rome'] (ver a saída real abaixo)
    #
    # Saída real verificada ao testar esta função:
    #   find_location_mentions("Trip to Dubai")                   -> ['dubai']
    #   find_location_mentions("Plan a trip from Bangladesh to Japan")
    #                                                             -> ['bangladesh', 'japan']
    #   find_location_mentions("Paris and Rome")                  -> ['paris', 'rome']
    return unique_mentions


def parse_route(query: str):
    """
    Interpreta uma consulta em linguagem natural e identifica origem/destino.

    As regras são verificadas nesta ordem:
      1. consultas globais;
      2. códigos IATA explícitos;
      3. expressões "from/to";
      4. menções conhecidas de cidades ou países.

    Retorna uma tupla (origem, destino):
      (None, None) -> todos os voos;
      ("DAC", "NRT") -> voo que sai de DAC e chega a NRT;
      ("DAC", None) -> todos os voos que saem de DAC;
      (None, "NRT") -> todos os voos que chegam a NRT.

    O módulo resolve nomes por meio de resolve_location_to_iata() e aplica
    DEFAULT_ORIGIN_IATA quando a consulta informar somente o destino.
    """

    # Normalização inicial: remove espaços das extremidades e mantém uma
    # versão em minúsculas para reconhecer palavras sem depender da capitalização.
    q = query.strip()
    q_lower = q.lower()

    # Expressões globais representam uma exceção: a consulta não deve aplicar
    # filtros de origem ou destino.
    global_keywords = [
        "all country",
        "all countries",
        "global flight",
        "global flights",
        "all flight",
        "all flights",
        "worldwide flight",
        "worldwide flights",
    ]

    # Se uma dessas expressões aparecer, devolvemos imediatamente uma consulta
    # sem filtros. Os primeiros "return" encerram a função e evitam verificações extras.
    if any(keyword in q_lower for keyword in global_keywords):
        return None, None

    # Busca códigos IATA explícitos com exatamente três letras maiúsculas.
    # Exemplo: "DAC to NRT" produz ["DAC", "NRT"].
    codes = re.findall(r"\b[A-Z]{3}\b", q)

    # Quando houver pelo menos dois códigos, seguimos a ordem em que aparecem:
    # o primeiro é a origem e o segundo é o destino.
    if len(codes) >= 2:
        dep = codes[0].upper()
        arr = codes[1].upper()
        return dep, arr

    # Tenta reconhecer a estrutura "from ORIGEM to DESTINO".
    # O trecho opcional final impede que palavras como "on" ou pontuação
    # sejam capturadas como parte dos nomes dos locais.
    match = re.search(
        # \b                 limita "from" a uma palavra completa;
        # from               procura literalmente a palavra "from";
        # \s+                exige pelo menos um espaço após "from";
        # (.+?)              grupo 1: origem com a menor captura possível;
        # \s+                separa a origem da próxima palavra;
        # \bto\s+            procura "to" como palavra completa e seus espaços;
        # (.+?)              grupo 2: destino com a menor captura possível;
        # (?:                inicia uma alternativa que termina a captura;
        #   \s+(?:on|for|under|including|with|in|at)\b
        #                    para antes de detalhes como "on", "for" ou "at";
        #   |[.!?]          ou para antes de pontuação final;
        #   |$               ou para no final da própria consulta;
        # )
        r"\bfrom\s+(.+?)\s+\bto\s+(.+?)(?:\s+(?:on|for|under|including|with|in|at)\b|[.!?]|$)",
        q_lower,
    )

    # O regex possui dois grupos: o primeiro é a origem e o segundo é o destino.
    # Cada texto é convertido para IATA separadamente, pois um dos locais pode ser desconhecido.
    if match:
        origin_text = match.group(1)
        dest_text = match.group(2)

        dep_iata = resolve_location_to_iata(origin_text)
        arr_iata = resolve_location_to_iata(dest_text)

        return dep_iata, arr_iata

    # Quando "to" aparece antes de "from", a intenção continua clara:
    # "to DESTINO from ORIGEM". Aqui apenas os grupos são invertidos ao devolver.
    match = re.search(
        r"\bto\s+(.+?)\s+\bfrom\s+(.+?)(?:\s+(?:on|for|under|including|with|in|at)\b|[.!?]|$)",
        q_lower,
    )

    if match:
        dest_text = match.group(1)
        origin_text = match.group(2)

        dep_iata = resolve_location_to_iata(origin_text)
        arr_iata = resolve_location_to_iata(dest_text)

        return dep_iata, arr_iata

    # Este bloco trata consultas que informam somente a origem.
    # None na segunda posição indica que não houve destino definido.
    #(?:[.!?]|$) = Pare quando encontrar ., !, ? ou o fim da consulta.
    match = re.search(r"\bfrom\s+(.+?)(?:[.!?]|$)", q_lower)

    if match:
        origin_text = match.group(1)
        dep_iata = resolve_location_to_iata(origin_text)
        return dep_iata, None

    # Este bloco trata consultas que informam somente o destino.
    # None na primeira posição indica que não houve origem definida.
    match = re.search(r"\bto\s+(.+?)(?:[.!?]|$)", q_lower)

    if match:
        dest_text = match.group(1)
        arr_iata = resolve_location_to_iata(dest_text)
        return None, arr_iata

    # Como última tentativa textual, procura nomes conhecidos sem exigir
    # palavras como "from" ou "to".
    mentions = find_location_mentions(q)

    # Quando existem dois nomes, assumimos a ordem em que foram mencionados:
    # primeiro origem, depois destino.
    if len(mentions) >= 2:
        dep_iata = resolve_location_to_iata(mentions[0])
        arr_iata = resolve_location_to_iata(mentions[1])
        return dep_iata, arr_iata

    # Com um único nome conhecido, adotamos uma convenção didática:
    # tratar o nome como destino e usar DEFAULT_ORIGIN_IATA como origem.
    if len(mentions) == 1:
        arr_iata = resolve_location_to_iata(mentions[0])
        return DEFAULT_ORIGIN_IATA, arr_iata

    # Nenhuma das regras encontrou uma rota; então, a busca permanece global.
    return None, None


def format_flight(flight: dict):
    # Lê a companhia aérea e usa um texto substituto quando o campo estiver ausente ou vazio.
    airline = flight.get("airline", {}).get("name") or "Unknown airline"
    # Lê o identificador IATA do voo, com uma alternativa legível para dados incompletos.
    flight_number = flight.get("flight", {}).get("iata") or "Unknown flight number"
    # Guarda o status do voo ou informa que a API não forneceu essa informação.
    status = flight.get("flight_status") or "Unknown"

    # Obtém os objetos de partida e chegada; também trata valores nulos como dicionários vazios.
    dep = flight.get("departure", {}) or {}
    arr = flight.get("arrival", {}) or {}

    # Extrai os dados de partida, substituindo valores ausentes por mensagens ou "N/A".
    dep_airport = dep.get("airport") or "Unknown departure airport"
    dep_iata = dep.get("iata") or "Unknown"
    dep_terminal = dep.get("terminal") or "N/A"
    dep_gate = dep.get("gate") or "N/A"
    dep_scheduled = dep.get("scheduled") or "Unknown"
    # Mantém o valor numérico do atraso para distinguir zero de dado ausente.
    dep_delay = dep.get("delay")
    # Acrescenta a unidade ao atraso; se ele não existir, mostra "N/A".
    dep_delay_text = f"{dep_delay} minutes" if dep_delay is not None else "N/A"

    # Extrai os mesmos campos para a chegada, também com alternativas para dados ausentes.
    arr_airport = arr.get("airport") or "Unknown arrival airport"
    arr_iata = arr.get("iata") or "Unknown"
    arr_terminal = arr.get("terminal") or "N/A"
    arr_gate = arr.get("gate") or "N/A"
    arr_scheduled = arr.get("scheduled") or "Unknown"
    # Guarda o atraso de chegada sem confundir atraso zero com ausência de informação.
    arr_delay = arr.get("delay")
    # Formata o atraso com unidade ou indica que o dado não foi informado.
    arr_delay_text = f"{arr_delay} minutes" if arr_delay is not None else "N/A"

    # Monta um bloco legível com companhia, número, status e detalhes dos dois extremos do voo.
    # strip() remove as quebras de linha em excesso no início e no fim do texto formatado.
    return f"""
Airline: {airline}
Flight: {flight_number}
Status: {status}

Departure:
- Airport: {dep_airport}
- IATA: {dep_iata}
- Terminal: {dep_terminal}
- Gate: {dep_gate}
- Scheduled: {dep_scheduled}
- Delay: {dep_delay_text}

Arrival:
- Airport: {arr_airport}
- IATA: {arr_iata}
- Terminal: {arr_terminal}
- Gate: {arr_gate}
- Scheduled: {arr_scheduled}
- Delay: {arr_delay_text}
""".strip()


def search_flights(query: str, limit: int = 10):
    # Sem a chave, não há como autenticar a chamada; devolve instruções de configuração ao chamador.
    if not API_KEY:
        return (
            "Flight API error: AVIATIONSTACK_API_KEY is missing.\n"
            "Please add this in your .env file:\n"
            "AVIATIONSTACK_API_KEY=your_api_key_here"
        )

    # Analisa o texto natural para obter os códigos IATA que serão enviados como filtros.
    dep_iata, arr_iata = parse_route(query)

    # Prepara os parâmetros da API: credencial e quantidade máxima de resultados solicitada.
    params = {
        "access_key": API_KEY,
        # A API aceita no máximo 100 resultados por chamada, mesmo que limit seja maior.
        "limit": min(limit, 100),
    }

    # Inclui o filtro de origem somente quando foi identificado um aeroporto de partida.
    if dep_iata:
        params["dep_iata"] = dep_iata

    # Inclui o filtro de destino somente quando foi identificado um aeroporto de chegada.
    if arr_iata:
        params["arr_iata"] = arr_iata

    try:
        # Faz a requisição HTTP com os parâmetros e encerra a espera após 30 segundos.
        response = requests.get(BASE_URL, params=params, timeout=30)
        # Interpreta o corpo da resposta como JSON para acessar voos ou erros da API.
        data = response.json()
    except requests.exceptions.RequestException as e:
        # Converte falhas de conexão, timeout e outros erros de requisição em uma mensagem retornável.
        return f"Flight API request failed: {e}"
    except ValueError:
        # A resposta chegou, mas não pôde ser interpretada como JSON válido.
        return "Flight API returned invalid JSON."

    # A API pode responder com um objeto de erro em vez de uma lista de voos.
    if "error" in data:
        # Guarda os detalhes do erro para incluí-los na mensagem devolvida.
        error = data["error"]
        return (
            "Flight API error:\n"
            f"Code: {error.get('code', 'Unknown')}\n"
            f"Message: {error.get('message', 'Unknown error')}"
        )

    # Extrai a lista de voos; se a chave "data" estiver ausente, usa uma lista vazia.
    flight_data = data.get("data", [])

    # Uma lista vazia significa que não há voos ao vivo para a busca recebida.
    if not flight_data:
        # Começa sem complemento de rota e o preenche conforme os filtros existentes.
        route_text = ""

        # Quando ambos os extremos existem, descreve a rota completa.
        if dep_iata and arr_iata:
            route_text = f" for route {dep_iata} to {arr_iata}"
        # Quando só há origem, descreve o ponto de partida.
        elif dep_iata:
            route_text = f" from {dep_iata}"
        # Quando só há destino, descreve o ponto de chegada.
        elif arr_iata:
            route_text = f" to {arr_iata}"

        # Explica a ausência de resultados e esclarece que esta API não fornece tarifas.
        return (
            f"No live flight data found{route_text}.\n\n"
            "Note: AviationStack provides live/status flight data, not ticket prices. "
            "For actual fare prices, use a flight-pricing API such as Amadeus."
        )

    # Usa esta descrição se nenhum filtro de rota tiver sido identificado.
    route_info = "Global live flights"

    # Personaliza o título conforme a rota completa, a origem ou o destino filtrado.
    if dep_iata and arr_iata:
        route_info = f"Live flights from {dep_iata} to {arr_iata}"
    elif dep_iata:
        route_info = f"Live flights from {dep_iata}"
    elif arr_iata:
        route_info = f"Live flights to {arr_iata}"

    # Limita os resultados ao pedido original e transforma cada registro em texto legível.
    formatted_flights = [format_flight(flight) for flight in flight_data[:limit]]

    # Devolve o título da busca seguido dos voos, separados por uma linha visual.
    return f"{route_info}\n\n" + "\n\n---\n\n".join(formatted_flights)


if __name__ == "__main__":
    # Executa exemplos somente quando este arquivo é iniciado diretamente, não quando é importado.
    # Este pedido testa uma consulta com destino e origem descritos por nomes de países.
    print(search_flights("Plan a 7 days Japan trip from Bangladesh"))
    # Imprime uma linha divisória entre os dois exemplos no terminal.
    print("\n" + "=" * 80 + "\n")
    # Este exemplo pede dados globais, sem filtrar por uma rota específica.
    print(search_flights("all country flight info"))