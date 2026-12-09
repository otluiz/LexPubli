<!-- Arquivo:  docs/architecture/decisions/ADR-0018-atendente-automatico-no-whatsapp.md
     Função:   define o atendente automático da conversa individual no
               WhatsApp: um modelo de linguagem pronto que consulta os dados
               públicos do LexPubli (não um modelo treinado), orquestrado
               pelo n8n, do lado público e sem atravessar para o LexLearn. -->

# ADR-0018: Atendente automático no WhatsApp

- Status: **Proposto**
- Data: 2026-11-28 (escrita fora do repositório como "ADR-0016")
- Revisado: 2026-12-03 (renumerada para 0018; o atendente fica do lado do
  LexPubli e não lê o LexLearn, como no desenho da suíte; dúvida jurídica
  sempre com uma pessoa; o modelo não é o Ollama do gpu01)
- Revisado: 2026-12-08 (o número do projeto será um chip novo, exclusivo
  do LexPubli; ver passo 2 da ordem de implementação)
- Revisado: 2026-12-08 (D9: base de perguntas e respostas que cresce com
  revisão humana; o atendente se especializa pela base, não pelo modelo)
- Autor: Prof. Othon Luiz
- Módulo: LexStudy (ADR-0011: módulo do LexPubli)
- Relacionados: ADR-0002 (fonte oficial), ADR-0005 (fronteira com o
  LexLearn), ADR-0017 (escada de oferta; D5.2), SPEC-0002 (D9, D10 e D12),
  SPEC-0004 (boletim), `desenho-suite-com-ia.md` (agente "Atender"); no
  LexLearn, ADR-0004_LL e ADR-0008_LL (um modelo por vez no gpu01),
  ADR-0007_LL (cadastro) e ADR-0012_LL (isolamento)

## Contexto

A ADR-0017 separa os papéis: os **canais** do WhatsApp e do Telegram
divulgam (SPEC-0002 D12), e a **conversa individual** vende. Quem marcou
"Quero receber contato pelo WhatsApp" (SPEC-0002 D9) ou escreve para o
número do projeto quer perguntar: que concurso, que prazo, o que a vitrine
mostra, quando o LexLearn abre. Responder à mão não escala para uma pessoa
só.

O desenho da suíte (`desenho-suite-com-ia.md`) já prevê um agente
"Atender", do lado do LexPubli, para depois, com duas regras: automático só
com a API oficial do WhatsApp, e nunca dúvida jurídica sozinho. Esta ADR
diz como ele funciona.

Restrições externas verificadas em 28/11/2026:

- **Canal não conversa.** Responder um a um, de forma automática, exige a
  API oficial do WhatsApp Business, que é paga.
- **Política de IA da Meta (em vigor desde 15/01/2026).** A API do WhatsApp
  Business proíbe chatbots de IA de uso geral, isto é, provedores de IA que
  distribuem o próprio assistente pelo WhatsApp. O atendimento de uma
  empresa aos seus clientes, sobre o próprio produto, continua permitido. O
  atendente desta ADR fica dentro dessa linha (D2).

## Decisões

### D1: Modelo pronto consultando os dados, orquestrado pelo n8n

Não se treina modelo próprio. Os dados de concurso mudam toda semana; um
modelo treinado nasce desatualizado e não sabe dizer de onde tirou a
resposta.

O **n8n** recebe a mensagem da API do WhatsApp, consulta os dados públicos
do LexPubli, passa o que achou a um modelo de linguagem pronto (RAG) e
devolve a resposta. O n8n é o encanamento; o modelo só redige a partir do
que foi consultado.

O modelo **não é o Ollama do gpu01**: ele é do LexLearn, roda um modelo por
vez e não atende agente do lado público (ADR-0004_LL, ADR-0008_LL). Onde o
modelo roda é a mesma pergunta em aberto do agente "Divulgar" no desenho da
suíte, e as duas se resolvem juntas.

### D2: O atendente só fala do produto

Escopo fechado: concursos e trilhas do radar, prazos, o que a vitrine e
cada degrau da escada entregam (ADR-0017 D2), quando o LexLearn abre, como
entrar na lista de espera. Pergunta fora disso recebe uma resposta curta
dizendo que o atendente não cobre o assunto. Isso o mantém na categoria
"empresa atendendo cliente" da política da Meta e evita que ele invente.

### D3: Resposta só do banco, com link oficial

Mesma regra do boletim (SPEC-0004 D2) e da ADR-0002: todo dado de concurso
na resposta vem do banco e leva o link da fonte oficial. Se a consulta não
achar o dado, o atendente diz que não sabe e oferece uma pessoa. Nenhum
número, data ou prazo sai da cabeça do modelo.

### D4: Passagem para uma pessoa

O atendente passa a conversa para uma pessoa quando:

- a pergunta é **jurídica** (interpretação de edital, recurso, direito do
  candidato): nunca responde sozinho;
- o assunto é preço fora da tabela, desconto ou negociação;
- a pessoa pede;
- a consulta não acha a resposta;
- a conversa é reclamação ou pagamento.

A pessoa assume no mesmo número, e o atendente não responde enquanto ela
estiver na conversa.

### D5: Do lado do LexPubli, sem atravessar a fronteira

O atendente é o agente "Atender" do desenho da suíte, e segue a regra de
lá: cada agente roda e lê só do seu lado.

- **Lê do LexPubli** só dados públicos, por um endpoint somente leitura:
  concursos, trilhas, prazos, edições do boletim, a vitrine. Nada que a
  página pública não mostre.
- **Não lê o LexLearn**, nem por API, nem por banco, nem por MCP (ADR-0005,
  ADR-0012_LL). Também não lê a lista de leads: só conversa com quem
  escreveu.
- O n8n roda fora do núcleo do gpu01.

### D6: Quem já é aluno vai para o LexLearn

O atendente do LexPubli não reconhece aluno nem trata de conta, acesso ou
pagamento: isso é do LexLearn, que é o dono do relacionamento com quem
comprou (ADR-0017 D5.4). Quando a conversa é sobre isso, ele manda o link
do suporte do LexLearn ou passa para uma pessoa.

Se o LexLearn quiser um atendente para os seus alunos, ele será outro
agente, do lado de lá, com ADR própria (_LL). Dúvidas sobre concursos
continuam com o atendente do LexPubli, porque os dados são públicos.

### D7: Identificação e consentimento

- A primeira mensagem diz que quem responde é um atendente automático e
  como pedir uma pessoa.
- O telefone segue a SPEC-0002 D9 e D10: só com `consente_whatsapp_em`, só
  o número, apagado no descadastro.
- Responder a quem escreveu não depende de consentimento; mandar mensagem
  depois, por iniciativa do projeto, depende. Essas mensagens seguem as
  regras da API oficial (modelos aprovados e aceite do destinatário).

### D8: Sem API não oficial

Nada de Evolution API, Baileys ou outra conexão não oficial. O número pode
ser banido no meio de uma campanha, e com ele se vai a lista inteira.

### D9: Base de perguntas que cresce com revisão humana

O atendente se especializa pela **base**, não pelo modelo. Ao lado dos
dados de concurso (D3), o RAG consulta uma **base de perguntas e respostas
aprovadas** sobre o produto: como funciona a vitrine, o que cada degrau
entrega, como entrar na lista de espera, perguntas frequentes.

O ciclo de aprendizado:

1. **Base inicial.** Antes de ligar o atendente, monta-se a base com as
   perguntas que já se sabe que virão.
2. **Registro.** Cada conversa fica registrada: pergunta, resposta dada,
   se houve passagem para uma pessoa (D4) e o que ela respondeu.
3. **Revisão.** Uma pessoa revisa as conversas periodicamente. Resposta
   boa vira entrada aprovada; resposta ruim é corrigida antes de entrar.
   Nada entra na base sem aprovação humana.
4. **Período de treino.** No primeiro mês, a revisão é frequente e o
   atendente passa para uma pessoa com mais facilidade. Depois, a revisão
   fica por amostragem (ver Riscos).

Limites:

- **A base não guarda dado de concurso.** Prazo, data, vaga e valor vêm
  sempre do banco, com link oficial (D3). Uma resposta aprovada que cite
  concurso guarda a forma da resposta, não o dado.
- **Resposta jurídica não vira entrada**, mesmo que uma pessoa a tenha
  dado (D4): a próxima pergunta parecida continua indo para uma pessoa.
- **O registro não guarda o telefone.** As conversas entram na base sem
  identificar quem perguntou (D7, SPEC-0002 D10).
- **Sem fine-tuning.** Continua valendo a D1: os pesos do modelo não
  mudam. Por isso a base funciona igual com modelo local ou por API, e
  trocar de modelo não perde o que foi aprendido.

## Fluxo

```mermaid
flowchart LR
  subgraph PUB["Lado público (LexPubli)"]
    M([Mensagem no WhatsApp<br/>API oficial · D8]) --> N[n8n]
    N --> Q{Assunto?<br/>D2}
    Q -- concurso, vitrine, lista de espera --> R[Consulta o endpoint<br/>somente leitura · D5<br/>e a base aprovada · D9]
    R --> A{Achou?<br/>D3}
    A -- sim --> L[Modelo redige<br/>com o link oficial · D1]
    L --> OK([Resposta ao candidato])
    A -- não --> P
    Q -- jurídico, preço, pagamento,<br/>reclamação, pede pessoa --> P[Passa para uma pessoa · D4]
    Q -- fora do produto --> F([Resposta curta:<br/>não cobre o assunto])
    OK --> REG[(Registro sem telefone · D9)]
    P --> REG
    REG --> REV[Revisão humana] --> BASE[(Base aprovada)]
  end
  subgraph LL["Lado do LexLearn"]
    S([Suporte ao aluno<br/>ADR própria _LL])
  end
  Q -- conta, acesso de aluno --> S
  X[[Proibido: ler o LexLearn,<br/>a lista de leads ou o Ollama do gpu01]]
```

## Consequências

**Positivas.** O atendimento escala sem uma pessoa no telefone o dia todo.
As respostas seguem a mesma regra de credibilidade do portal. O atendente
não abre nenhum caminho novo entre o lado público e o LexLearn. Ele melhora
com o uso sem treinar modelo, e o que aprende não depende do modelo
escolhido (D9).

**Negativas.** Custo da API oficial do WhatsApp e do modelo por conversa.
Uma peça nova para operar (n8n, número, modelos de mensagem). O aluno com
problema de conta é mandado para outro lugar, em vez de ser resolvido ali.
A revisão da base (D9) é trabalho humano recorrente, maior no primeiro mês.

**Riscos.** O atendente inventa um prazo ou promete o que o degrau não
entrega. Mitigação: D3 (só do banco, com link), D2 (escopo fechado), D9
(só entra na base o que foi aprovado) e revisão de conversas por
amostragem.

## Ordem de implementação

1. Decidir onde roda o modelo do lado público (junto com o "Divulgar").
2. Número na API oficial do WhatsApp Business e n8n fora do núcleo.
   O número é um **chip novo, exclusivo do LexPubli** (decidido em
   08/12/2026), sem uso pessoal nem de outro projeto:
   - não ativar o WhatsApp nem o WhatsApp Business no aplicativo com esse
     chip; o número entra limpo no cadastro da API oficial;
   - o chip serve para a verificação (SMS ou ligação) e para recuperar a
     conta; o atendimento corre pela API e pelo n8n, não pelo aparelho;
   - manter a linha ativa (recarga ou plano), para a operadora não
     reciclar o número;
   - o número em si não fica registrado neste documento.
3. Endpoint somente leitura do LexPubli com os dados públicos (D5).
4. Base inicial de perguntas e respostas (D9, passo 1).
5. Pré-venda com RAG, link oficial, passagem para uma pessoa e registro
   das conversas para revisão (D9).
6. Ligar a caixa do WhatsApp da SPEC-0002 (`LEXPUBLI_CAPTURA_TELEFONE`)
   só quando os passos 2 a 5 estiverem no ar (SPEC-0002 D10).
