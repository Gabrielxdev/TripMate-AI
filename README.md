# TripMate AI

**Um planejador de viagens com vários agentes de IA, feito com LangGraph e FastAPI.**

Você escreve o que quer em uma frase. O TripMate busca voos, pesquisa hotéis, monta o roteiro e devolve tudo organizado em uma página só.

---

## Índice

1. [Para que serve](#para-que-serve)
2. [Como funciona](#como-funciona)
3. [Arquitetura](#arquitetura)
4. [Como rodar](#como-rodar)
5. [Como usar](#como-usar)
6. [Limitações](#limitações)
7. [Próximos passos](#próximos-passos)

---

## Para que serve

Planejar uma viagem costuma significar várias abas abertas: uma para voos, outra para hotéis, outra para o que fazer em cada dia. O TripMate junta essas etapas em um pedido só.

Um exemplo de pedido:

```text
Plan a 5 days trip from Dhaka to Tokyo.
```

A resposta vem dividida em seis partes:

1. Resumo da viagem
2. Informações de voo
3. Sugestões de hotel
4. Roteiro dia a dia
5. Orçamento estimado
6. Recomendações finais

O projeto também serve como material de estudo. O código é comentado em português e mostra, na prática, como um grafo de agentes compartilha informações.

---

## Como funciona

Pense em uma pequena agência de viagens com quatro especialistas. Cada um faz a sua parte, anota o resultado em uma ficha comum e passa a vez.

| Ordem | Agente | O que faz | O que usa |
|---|---|---|---|
| 1 | `flight_agent` | Identifica origem e destino e busca voos | AviationStack |
| 2 | `hotel_agent` | Pesquisa hotéis para o pedido | Tavily |
| 3 | `itinerary_agent` | Monta o roteiro com voos e hotéis em mãos | Groq (`openai/gpt-oss-120b`) |
| 4 | `final_agent` | Organiza tudo na resposta final | Groq (`openai/gpt-oss-120b`) |

A "ficha comum" é o **estado compartilhado**, chamado `TravelState`:

| Campo | O que guarda |
|---|---|
| `user_query` | O pedido original |
| `flight_results` | O texto com os voos encontrados |
| `hotel_results` | O texto com os resultados de hotéis |
| `itinerary` | O roteiro criado pela IA |
| `messages` | O histórico de mensagens, incluindo a resposta final |
| `llm_calls` | Um contador que soma 1 a cada agente executado |

O estado é salvo no **PostgreSQL** a cada etapa. Cada conversa tem um identificador próprio, o `thread_id`.

Ou seja: os agentes não conversam diretamente entre si. Eles leem e escrevem no mesmo estado, e o LangGraph cuida da ordem.

---

## Arquitetura

O diagrama abaixo mostra as ligações do grafo: os quatro nós em sequência, os serviços externos que cada um consulta e o PostgreSQL, que guarda o estado depois de cada passo.

![Ligações do grafo do TripMate AI: quatro nós em sequência, serviços externos acima e PostgreSQL embaixo](grafo_ligacoes.svg)

### O que o código faz hoje

O desenho é a referência do projeto, e a versão atual do código é um pouco mais simples. Este é o fluxo implementado:

```mermaid
flowchart LR
    U([Seu pedido]) --> F[1. Voos]
    F --> H[2. Hotéis]
    H --> I[3. Roteiro]
    I --> R[4. Resposta final]
    R --> S([Resposta na tela])

    F -.-> A[(AviationStack)]
    H -.-> T[(Tavily)]
    I -.-> G[(Groq)]
    R -.-> G
    F & H & I & R <--> P[(PostgreSQL<br/>estado salvo)]
```

| No desenho | No código atual |
|---|---|
| Agentes em paralelo | Os agentes rodam em sequência, um depois do outro |
| LLM Llama 3 | `openai/gpt-oss-120b`, via Groq |
| Tavily em vários agentes | Tavily só no agente de hotéis |
| Google Places e Google Maps | Ainda não integrados |
| Campo `final_response` | A resposta final fica em `messages` |

### Como a memória aparece no PostgreSQL

Este é um exemplo da tabela `checkpoints`, vista no pgAdmin:

![Tabela checkpoints no pgAdmin, com as colunas thread_id, checkpoint_ns, checkpoint_id e parent_checkpoint_id](checkpoints_postgres.png)

Cada linha é uma "foto" do estado em um momento da execução:

| Coluna | O que significa |
|---|---|
| `thread_id` | A conversa a que a linha pertence (`test_user` no exemplo) |
| `checkpoint_id` | O identificador daquela foto do estado |
| `parent_checkpoint_id` | A foto anterior. Fica vazio na primeira da conversa |

Ou seja: seguindo o `parent_checkpoint_id`, dá para refazer o caminho da execução passo a passo.

O LangGraph cria quatro tabelas sozinho: `checkpoints`, `checkpoint_blobs`, `checkpoint_writes` e `checkpoint_migrations`.

---

## Como rodar

### O que você precisa

- Python 3.13 (versão usada no desenvolvimento)
- Um banco PostgreSQL, local ou hospedado
- Chaves de API da [Groq](https://console.groq.com), da [Tavily](https://tavily.com) e da [AviationStack](https://aviationstack.com)

### 1. Baixe o projeto

```bash
git clone https://github.com/Gabrielxdev/TripMate-AI.git
cd TripMate-AI
```

### 2. Crie o ambiente virtual

```bash
python -m venv .venv
```

Ative no Windows (PowerShell):

```powershell
.venv\Scripts\Activate.ps1
```

Ative no Linux ou macOS:

```bash
source .venv/bin/activate
```

### 3. Instale as dependências

```bash
pip install -r requirements.txt
```

### 4. Configure o arquivo `.env`

Crie um arquivo chamado `.env` na raiz do projeto:

```env
GROQ_API_KEY=sua_chave_groq
TAVILY_API_KEY=sua_chave_tavily
AVIATIONSTACK_API_KEY=sua_chave_aviationstack
DATABASE_URL=postgresql://usuario:senha@host:5432/banco

# Opcional: aeroporto de origem quando o pedido cita só um lugar (padrão: DAC)
DEFAULT_ORIGIN_IATA=GRU
```

Se o seu PostgreSQL for local e sem SSL, acrescente `?sslmode=disable` ao final da `DATABASE_URL`. Sem isso, a aplicação exige conexão criptografada.

O `.env` já está no `.gitignore`. Não publique suas chaves.

### 5. Suba a aplicação

```bash
python app.py
```

Abra [http://127.0.0.1:8000](http://127.0.0.1:8000) no navegador. As tabelas do banco são criadas sozinhas na primeira execução.

---

## Como usar

### Pela página

Esta é a tela inicial do TripMate AI:

![Tela inicial do TripMate AI, com a caixa de pedido, o botão Generate Plan e os exemplos rápidos](tela_inicial.png)

1. Escreva o pedido na caixa de texto, ou clique em um dos exemplos.
2. Clique em **Generate Plan** (ou `Ctrl + Enter`).
3. Leia o plano, copie o texto ou baixe em PDF.

**Como escrever o pedido para ter melhores voos:** informe os dois lugares, no formato `from ... to ...`.

| Pedido | O que a busca entende |
|---|---|
| `Plan a 5 days trip from Dhaka to Tokyo.` | Origem DAC, destino NRT |
| `Trip from Sao Paulo to Paris.` | Origem GRU, destino CDG |
| `Plan a 7 days Japan trip from Bangladesh` | Só a origem (DAC). O destino se perde |

A interpretação da rota é feita por regras, não pela IA. Vale conferir a rota que aparece no resultado.

### Pela API

| Método | Rota | Para que serve |
|---|---|---|
| `GET` | `/` | Página principal |
| `POST` | `/api/travel` | Gera o plano de viagem |
| `GET` | `/health` | Verifica se a API está no ar |

Exemplo (no Linux, macOS ou Git Bash):

```bash
curl -X POST http://127.0.0.1:8000/api/travel \
  -H "Content-Type: application/json" \
  -d '{"message": "Plan a 5 days trip from Dhaka to Tokyo."}'
```

A resposta traz `answer`, `thread_id`, `flight_results`, `hotel_results`, `itinerary` e `llm_calls`.

### Estrutura de pastas

```text
TripMate-AI/
├── app.py               # Rotas da API (FastAPI)
├── backend.py           # Estado, agentes e grafo (LangGraph)
├── tools/
│   ├── flight_tool.py   # Busca de voos e leitura da rota
│   └── tavily_tool.py   # Busca na web
├── templates/
│   └── index.html       # Página principal
├── static/
│   ├── script.js        # Comportamento da página
│   └── style.css        # Visual
├── grafo_ligacoes.svg   # Diagrama das ligações do grafo
├── checkpoints_postgres.png  # Exemplo da tabela de checkpoints
├── tela_inicial.png     # Print da interface
└── requirements.txt     # Dependências
```

---

## Limitações

Um ponto para ser transparente, antes de usar o plano em uma viagem de verdade:

- **Não há preço de passagem.** A AviationStack informa status de voos, não tarifas. O orçamento da resposta é uma estimativa da IA.
- **A busca de voos não filtra por data.** Ela mostra voos ao vivo da rota.
- **Hotéis vêm de busca na web.** Confirme preço e disponibilidade direto no site.
- **A conversa é salva, mas não é lembrada.** O histórico fica no banco, mas cada agente considera apenas o pedido atual.
- **Interface em inglês.** Os exemplos de pedido também.

---

## Próximos passos

Ideias para aproximar o código do desenho da arquitetura:

- [ ] Rodar voos e hotéis em paralelo
- [ ] Integrar Google Places e Google Maps
- [ ] Usar o histórico da conversa nas respostas
- [ ] Interpretar a rota com ajuda da IA
- [ ] Consultar preços de passagem em uma API de tarifas

---

## Para fechar

O TripMate mostra uma ideia simples: dividir um problema grande em agentes pequenos, cada um com uma tarefa clara, ligados por um estado compartilhado. Ficou com alguma dúvida ou tem uma sugestão? Abra uma *issue* no repositório.

Boa viagem.
