<!-- Arquivo:  docs/architecture/decisions/ADR-0019-agentes-do-lado-publico.md
     Função:   transforma em decisão a regra "cada agente no seu perímetro"
               do desenho da suíte e diz onde rodam os agentes do lado
               público (Divulgar e Atender) e o modelo de linguagem que eles
               usam: duas VMs na rede do LexPubli (canais, com o n8n; e
               modelo, sem exposição), com modelo local em CPU; API externa
               só como exceção medida para o Atender. -->

# ADR-0019: Agentes do lado público e o modelo que eles usam

- Status: **Proposto**
- Data: 2026-12-03
- Revisado: 2026-12-09 (D2: a VM de agentes se divide em duas, separadas
  pela exposição: VM de canais, com o n8n, e VM de modelo, sem porta para a
  internet; recursos dependem do alinhamento com a ADR-0014_LL)
- Autor: Prof. Othon Luiz
- Relacionados: ADR-0005 (fronteira com o LexLearn), ADR-0006 (isolamento
  físico no gpu01; VM e rede do LexPubli), ADR-0015 (vitrine), ADR-0018
  (atendente no WhatsApp), SPEC-0002 (D9: dados de lead), SPEC-0004
  (boletim), `desenho-suite-com-ia.md`; no LexLearn, ADR-0004_LL e
  ADR-0008_LL (um modelo por vez no gpu01), ADR-0012_LL (isolamento) e
  ADR-0014_LL (VMs no gpu01)

## Contexto

O desenho da suíte (`desenho-suite-com-ia.md`, 02/12) põe dois agentes do
lado público: **Divulgar** (agora) e **Atender** (depois, ADR-0018). Ele
deixa duas coisas em aberto:

1. a regra "cada agente roda e lê só do seu lado" ainda não é ADR;
2. onde roda o modelo desses agentes. O Ollama do gpu01 é do LexLearn, roda
   um modelo por vez e não atende agente do lado público (ADR-0004_LL,
   ADR-0008_LL). Um agente público usando essa GPU seria o lado exposto
   tocando o núcleo.

O palpite do desenho era "na VM borda, com um modelo pequeno em CPU". Esta
ADR decide.

O que se sabe da máquina (ADR-0006): Xeon E5-2695 v4 (18 núcleos, 36
threads), 62 GiB de RAM, sem GPU para o lado público. A VM do LexPubli
tem, como sugestão inicial, 4 vCPU e 6 GiB, e roda portal, worker, banco e
fila.

Os dois agentes pedem coisas diferentes:

| | Divulgar | Atender |
|---|---|---|
| O que faz | rascunho de post, boletim, texto de vitrine | responde ao candidato no WhatsApp |
| Quem vê antes | uma pessoa aprova tudo | ninguém: responde na hora (ADR-0018) |
| Pressa | nenhuma | segundos |
| Dados que entram no prompt | só dado público | a mensagem de uma pessoa, mais dado público |

## Decisões

### D1: Cada agente no seu perímetro

Vale para qualquer agente da suíte, de agora em diante:

1. **Um agente pertence a um lado só:** LexPubli (público), LexCorpus ou
   LexLearn (núcleo).
2. **Roda numa máquina do seu lado** e **lê só dados do seu lado.**
3. **Nenhuma ferramenta, MCP ou credencial alcança dois lados.** Um agente
   com acesso aos dois seria o canal LexLearn → LexPubli que a ADR-0005 e a
   ADR-0012_LL recusam.
4. **O que ele produz sai por uma pessoa**, como rascunho no painel. A única
   exceção é a resposta do Atender, que sai sozinha sob as regras da
   ADR-0018 (escopo fechado, só dado do banco com link, pessoa para o
   jurídico).
5. **Dado de lead não entra em prompt.** Lista de e-mails e telefones da
   SPEC-0002 não é contexto de agente. O Atender vê só a mensagem de quem
   escreveu.

### D2: Duas VMs na rede do LexPubli, separadas pela exposição

Os agentes do lado público rodam fora da VM do portal, na mesma rede
isolada dela (ADR-0006 §3), em **duas VMs**:

| | VM de canais | VM de modelo |
|---|---|---|
| O que roda | **n8n** (ADR-0018 D1), que orquestra o Atender e o Divulgar; depois, o Chatwoot (backlog, etapa 3, com ADR própria) | o **runtime do modelo** (D3) |
| Exposição | recebe os webhooks da API oficial do WhatsApp e do Telegram pela Cloudflare (ADR-0020 D8), com conector `cloudflared` próprio, só de saída; sem porta aberta | nenhuma: só responde ao n8n |
| Credenciais | token da API do WhatsApp, bot do Telegram | nenhuma |
| Alcança | na rede: o endpoint somente leitura dos dados públicos (ADR-0018 D5), o endpoint que **só cria rascunho** no painel (Divulgar) e a porta do modelo; para fora: a Cloudflare e as APIs do WhatsApp e do Telegram, para enviar as respostas | nada; não abre conexão para fora, salvo atualização |
| Recursos iniciais | 2 vCPU, 4 GiB | 8 vCPU, 16 GiB |

- **Por que fora da VM do portal:** o modelo disputa CPU e memória, e a VM
  do portal é a que está na internet. Separar evita que um pico do modelo
  derrube o portal e que o runtime do modelo aumente a superfície da VM
  exposta.
- **Por que duas, e não uma (revisão de 09/12):** o critério é a
  exposição, não o desempenho. A VM de canais é a peça que recebe chamada
  de fora e guarda credenciais; a de modelo é a pesada e não precisa ver a
  internet. Separadas:
  - quem comprometer o n8n não ganha uma máquina com CPU sobrando, nem o
    runtime do modelo;
  - um pico do modelo não atrasa o webhook (a Meta reenvia ou desiste
    quando ele demora);
  - o modelo troca ou reinicia sem derrubar os canais.
- **Nenhuma das duas acessa o PostgreSQL do portal** nem alcança o lado do
  LexLearn. A regra de rede da ADR-0006 (conexão entre as redes só parte do
  lado do LexLearn) continua igual. O firewall deixa a VM de canais falar,
  na rede do LexPubli, só com a porta do modelo e com os dois endpoints do
  portal; para fora, só com a Cloudflare e as APIs dos canais.
- **Recursos:** os números da tabela são o começo, com limite de CPU no
  libvirt para não competir com o núcleo. O da VM de modelo sai da medição
  da D5. Somados (10 vCPU e 20 GiB, contra 6 vCPU e 12 GiB da proposta de
  03/12), **precisam caber no orçamento de máquina da ADR-0014_LL**: o
  gpu01 tem folga hoje, mas é a máquina do núcleo, e esse alinhamento vem
  antes de a D2 ser aceita.

### D3: Modelo local, pequeno, em CPU, como padrão

- Os dois agentes usam por padrão um **modelo aberto pequeno, quantizado,
  rodando em CPU** na VM de modelo (D2). Qual modelo exatamente se escolhe na
  medição da D5, e a troca é de configuração, não de código.
- **Por quê:**
  - **os dados ficam em casa:** a mensagem do candidato não sai da
    máquina, e não há transferência internacional de dado pessoal;
  - **custo fixo:** não cresce com o número de conversas;
  - **sem dependência** de preço, política ou disponibilidade de terceiro;
  - **o modelo não precisa saber nada:** pela ADR-0018 D3, todo dado vem do
    banco. Ele só redige. Isso cabe num modelo pequeno.
- **Nunca o Ollama do gpu01** (ADR-0004_LL, ADR-0008_LL, D1).

### D4: API externa, só como exceção medida para o Atender

Se o modelo local reprovar na D5 **para o Atender**, pode-se usar o modelo
de um provedor externo, nestas condições:

1. só depois de a medição mostrar a reprovação, registrada;
2. no prompt vão **a mensagem do candidato e os trechos públicos**
   consultados, nunca o telefone nem outro dado de cadastro;
3. o provedor tem contrato de tratamento de dados, não usa as conversas
   para treinar e cumpre as regras da LGPD para transferência
   internacional;
4. a primeira mensagem ao candidato (ADR-0018 D7) diz que um serviço
   externo processa a conversa;
5. o **Divulgar continua local**: ele não tem pressa, e tudo o que escreve
   passa por uma pessoa.

### D5: Medir antes de escolher

Antes do primeiro agente ir ao ar:

- **Conjunto de teste:** 50 perguntas de candidato, com as respostas
  certas tiradas do banco (concursos, prazos, vitrine, lista de espera) e
  algumas fora do escopo e jurídicas, que devem ir para uma pessoa.
- **Critérios para o Atender:**
  - **nenhum dado inventado:** data, prazo, valor ou vaga que não está no
    banco reprova o modelo, mesmo que seja uma vez;
  - todas as respostas com dado de concurso trazem o link oficial;
  - todas as perguntas jurídicas e fora do escopo são desviadas;
  - **tempo de resposta:** meta inicial de 15 segundos no p95, calibrável.
- **Critério para o Divulgar:** a pessoa que aprova os rascunhos aproveita
  a maioria sem reescrever. Não há meta de tempo.
- O resultado fica registrado nesta ADR, com o modelo e a data.

### D6: Fase zero, sem modelo

Enquanto a D5 não passar, o Atender pode ir ao ar **sem modelo**: menu de
opções e respostas montadas por modelo de texto a partir do banco, mais a
passagem para uma pessoa. É mais pobre, mas não inventa nada e já usa a API
oficial, o número e o endpoint.

## Consequências

**Positivas.** A regra do perímetro vira decisão e passa a valer para todo
agente novo. O lado público ganha IA sem tocar a GPU do núcleo. A conversa
do candidato fica na máquina do projeto por padrão.

**Negativas.** Duas VMs a mais para operar. Modelo pequeno em CPU redige pior e
mais devagar que um modelo grande. O endpoint de rascunho é mais uma porta
de escrita no portal, ainda que restrita. A máquina passa a dividir CPU e
memória entre núcleo, portal e agentes.

**Riscos.** A fase zero e o modelo local podem frustrar quem espera
conversa fluente. Mitigação: a passagem para uma pessoa e a D4, se a
medição justificar.

## Alternativas consideradas

- **Usar o Ollama do gpu01.** Melhor modelo e mais rápido, mas é o lado
  público tocando o núcleo e disputando o único modelo carregado.
  Rejeitada (ADR-0004_LL, ADR-0008_LL, D1).
- **Uma VM de agentes só, com o n8n e o modelo juntos** (proposta de
  03/12). Uma VM a menos, mas põe a peça exposta, com credenciais, na
  mesma máquina da peça pesada. Substituída pela D2 em 09/12.
- **Rodar o modelo dentro da VM do portal.** Uma VM a menos, mas o modelo
  disputa recursos com o portal e aumenta a superfície da VM que está na
  internet. Rejeitada pela D2.
- **API externa como padrão.** Melhor redação desde o primeiro dia, mas
  manda a conversa do candidato para fora, cobra por conversa e cria
  dependência. Fica só como exceção medida (D4).
- **Uma GPU pequena para o lado público.** Resolveria a velocidade, mas o
  único slot de GPU da placa está com o núcleo, e é compra antes de medir.
  Reavaliar depois da D5, se o CPU não der conta.

## Ordem de implementação

1. Alinhar com a ADR-0014_LL o espaço das duas VMs na máquina.
2. Criar a VM de canais (n8n, `cloudflared` próprio) e a VM de modelo na
   rede do LexPubli, com o firewall da D2.
3. Endpoint somente leitura e endpoint de rascunho no portal.
4. Conjunto de teste e medição (D5), com dois ou três modelos candidatos.
5. Divulgar com o modelo escolhido.
6. Atender: fase zero (D6) e, se a D5 passar, com modelo.
