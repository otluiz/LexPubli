<!-- Arquivo:  docs/architecture/decisions/ADR-0016-verticalizacao-do-edital-no-lexlearn.md
     Função:   tira a verticalização do edital (PoC A) do LexPubli e a deixa
               num lugar só, o parser do ADR-0013_LL §1, no LexLearn. Diz o
               que da estrutura do edital pode sair do LexLearn, por qual
               caminho chega ao portal e o que fazer enquanto esse caminho
               não existe. Revisa o ADR-0011 D3 e o ADR-0015 D6.2. -->

# ADR-0016: A verticalização do edital mora no LexLearn

- Status: **Aceito** em 2026-12-02 pelo dono do produto, com a D5 e a lista branca
- Data: 2026-12-01
- Revisado: 2026-12-02 (D3: amostras publicitárias; D5: aceita em princípio, com lista branca)
- Autor: Prof. Othon Luiz
- Revisa: ADR-0011 D3 (a PoC A sai do LexPubli) e ADR-0015 D6.2 (de onde
  vem o verticalizado da vitrine)
- Relacionados: ADR-0003 (editais na pasta), ADR-0005 (fronteira com o
  LexLearn), ADR-0006 §5 (o LexLearn busca, o LexPubli não escreve),
  ADR-0010 (dados do acervo no portal, em estudo), ADR-0011 (LexStudy é
  módulo do LexPubli), ADR-0015 (vitrine antes do edital); no LexLearn,
  ADR-0012_LL (isolamento) e ADR-0013_LL (§1, §2, §5 e Adendo A)

## Contexto

Em 01/12 apareceu uma duplicação entre os dois backlogs. Os dois descrevem o
**mesmo componente**, que lê o edital em PDF e produz uma estrutura
(disciplinas, tópicos, quadro de provas):

| Onde | O que diz |
|---|---|
| LexPubli, ADR-0011 D3 (PoC A) | PDF → JSON canônico versionado, com conferência humana e rastreabilidade (página e posição) |
| LexLearn, ADR-0013_LL §1 | parser determinístico, sem LLM, no padrão do DNA, com `precisa_confirmar[]` |

Um não cita o outro. Se os dois forem construídos, nascem dois schemas, duas
conferências humanas do mesmo edital e dois resultados que divergem na
primeira retificação.

A pergunta é quem precisa da estrutura para **trabalhar** e quem precisa dela
só para **mostrar**:

- **O LexLearn trabalha com ela.** Liga cada tópico à taxonomia (Adendo A), mede
  a cobertura (§2), calcula a incidência pelo DNA e monta o plano (§4 e §5).
  O léxico de cada banca, que o parser usa, também mora lá
  (`backend/aprendizado/bancas/`).
- **O LexPubli só a exibe**, na vitrine do ADR-0015.

O LexStudy continua sendo módulo do LexPubli (ADR-0011 D1). Este ADR muda
só **quem produz** o verticalizado, não quem o publica.

## Decisões

### D1: Um parser só, no LexLearn

- O verticalizado é produzido pelo parser do **ADR-0013_LL §1**. A PoC A
  **sai** do backlog do LexPubli.
- O PDF já chega ao LexLearn pelo caminho de hoje: o curador grava em
  `/data/raw/editais/` (ADR-0003) e o LexLearn busca (ADR-0006 §5). Nada muda
  nesse caminho.
- A **conferência humana acontece uma vez**, no LexLearn, pelo
  Administrador.
- A auditoria de licenças do ADR-0011 D5 (o `edital-verticalizado`, MIT, e
  as dependências) vai junto com o componente: é feita no LexLearn, no
  momento da incorporação.

### D2: Os requisitos do LexPubli entram no schema do LexLearn

O schema é do LexLearn e é versionado lá. Para servir à vitrine, ele precisa
trazer:

1. **rastreabilidade:** página e posição de cada item no PDF (ADR-0011 D3);
2. **identidade do documento:** órgão, cargo, ano, link oficial e checksum,
   que vêm do sidecar `edital-1.0` (ADR-0015 D5: sempre o ano, sempre o
   documento);
3. **versão:** edital de abertura ou retificação, com data;
4. **quadro de provas:** questões e peso por disciplina;
5. **tópicos com o texto original**, além de qualquer forma normalizada.

### D3: O que da estrutura pode sair do LexLearn

O ADR-0010 recomenda expor "só status de cobertura, nunca conteúdo". Aquele
cuidado protege o que o LexLearn **produz**. A estrutura do edital é
**derivada de documento público oficial** e não é material do LexLearn.

| Pode sair | Não sai |
|---|---|
| disciplinas, tópicos (texto original), quadro de provas, ano, link oficial | questões, resumos, flashcards, qualquer material gerado, **salvo as amostras da linha abaixo** |
| as **amostras publicitárias** do ADR-0015 D4 (revisão de 02/12): poucas questões por concurso, escolhidas e aprovadas pelo Administrador para publicação | o banco de questões, e qualquer questão que o Administrador não tenha aprovado para publicação |
| a incidência **agregada** por tópico, quando o ADR-0010 permitir | os vínculos internos com a taxonomia, o DNA bruto |
| o "o que mudou" entre o edital anterior e o novo | qualquer dado de estudante |

As amostras são exceção deliberada, e não brecha. O que a decisão de 02/11
protege é o **banco de questões e o acesso pago**, e não cada byte que sai do
LexLearn (decisão do dono do produto em 02/12). Uma questão que o
Administrador escolheu para virar peça publicitária é pública por natureza.

O "o que mudou" (ADR-0015 D5.5) é calculado **uma vez**, no LexLearn, onde
estão as duas versões. O §5 do ADR-0013_LL mostra o mesmo cálculo ao
estudante.

### D4: Caminho definitivo até o portal, a B-triangulada do ADR-0010

- O LexLearn **empurra** a estrutura (D3) ao LexCorpus, e o portal lê do
  LexCorpus. É o push do lado protegido do ADR-0006.
- Este ADR **não decide** o ADR-0010. Ele acrescenta mais um item ao que
  passaria por aquele canal, e um item maior que um status.
- Consequência: o ADR-0010 deixa de ser gargalo só da incidência (ADR-0015
  D6.3) e passa a ser também gargalo do verticalizado. **Precisa subir de
  prioridade.**

### D5: Caminho provisório, por curadoria manual (aceita em 02/12)

Sem um caminho provisório, a vitrine espera o ADR-0010. Isso perde a janela
pré-edital que o ADR-0015 D7 quis salvar.

**Decisão do dono do produto (02/12).** A decisão de 02/11 ("não abrir canal
LexLearn → LexPubli") protege o banco e o acesso pago contra **conexão entre
os sistemas**. Um arquivo levado por uma pessoa, com conteúdo escolhido para
ser público, não abre conexão nenhuma. A D5 cabe nela.

Como funciona:
- Enquanto a D4 não existir, e **só para os concursos da D9 do ADR-0015**
  (prioridade alta no radar), o Administrador do LexLearn **exporta** um
  **pacote de vitrine** conferido. O curador do LexPubli **importa** esse
  arquivo pelo painel e confere o que vai ao ar.
- O pacote leva a estrutura do edital e, quando houver, as amostras
  publicitárias (D3). Nada além disso.
- **Lista branca na importação.** O painel aceita só os campos da D3 e
  **recusa o arquivo inteiro** se encontrar qualquer outro campo. Um erro de
  exportação não leva nada além do permitido, e não há importação parcial.
- Nenhum processo de um lado alcança o outro. Quem leva o arquivo é uma
  pessoa, como o curador que já acha o edital anterior à mão no ADR-0014 e
  no ADR-0015 D6.1.
- **Termina, para a estrutura do edital,** quando a D4 existir. Se as
  amostras continuam pela curadoria depois disso, porque cada uma é decisão
  editorial, ou passam pela D4, fica para quando a D4 existir.

**Quando implementar.** Só quando o parser do ADR-0013_LL §1 existir, porque
antes dele não há o que exportar, e só se o ADR-0010 ainda não tiver data. As
amostras podem vir antes do parser, já que não dependem dele, mas continuam
presas ao parecer jurídico (ADR-0015 D4).

### D6: O que muda no ADR-0015

- **D6.2 (verticalização):** passa a depender do aceite do ADR-0013_LL (§1)
  e, até a D4, da D5 deste ADR.
- **D1 item 3 (esqueleto do roteiro):** o LexPubli ordena os tópicos com os
  campos que recebe (peso e, quando houver, incidência). Nenhuma lógica nova
  vem do LexLearn além dos dados da D3.
- **As regras da D5 não mudam:** o ano, o aviso, o link oficial, o mesmo
  órgão e cargo.

## Consequências

**Positivas.**
- Um parser, um schema, uma conferência. O verticalizado da vitrine e o do
  plano do estudante são o **mesmo dado**.
- A estrutura nasce onde estão a taxonomia, o léxico das bancas e o DNA, que
  é quem precisa dela para trabalhar.
- O LexPubli perde uma responsabilidade, o que reduz o risco de
  aplicação-canivete apontado no ADR-0011.

**Negativas / a monitorar.**
- **A vitrine passa a depender do LexLearn:** do aceite do ADR-0013_LL e,
  até a D4, de uma curadoria manual. Antes ela dependia só de código do
  próprio LexPubli.
- O ADR-0010 fica mais pesado: além do status, passa a carregar a estrutura
  do edital.
- Na D5, a mesma pessoa faz os dois papéis, Administrador e curador. Isso
  funciona com o volume da D9 e não escala sem a D4.

## Alternativas consideradas

- **Manter a PoC A no LexPubli e o §1 no LexLearn.** É o estado atual, com
  dois parsers. Rejeitada.
- **Uma biblioteca compartilhada, rodando nos dois projetos.** Resolve a
  duplicação de código, mas não a de execução: continuam duas conferências e
  dois resultados para o mesmo edital. A ligação com a taxonomia continuaria
  existindo só no LexLearn. Rejeitada.
- **Parser no LexPubli, e o JSON vai ao LexLearn pela pasta de editais.** É
  a alternativa mais forte. A pasta já é o ponto de contato permitido
  (ADR-0005 §2), então não haveria canal novo nem espera pelo ADR-0010.
  Rejeitada por três motivos:
  1. **Direção da confiança.** O PDF tem checksum e se confere com a fonte
     oficial. Um JSON produzido na VM exposta não se confere com fonte
     nenhuma. Se o lado exposto for comprometido, dado envenenado entra no
     núcleo, que é o que o ADR-0006 evita.
  2. **Dependência do léxico.** O parser segue o padrão do DNA e usa o
     léxico de cada banca, que mora no LexLearn.
  3. **Autoridade.** A conferência que vale para o plano do estudante
     ficaria fora do Administrador do LexLearn (ADR-0005 §2).
- **O LexStudy inteiro no LexLearn.** Já foi recusado no ADR-0011 (o
  LexLearn não tem superfície pública). Exigiria uma rota pública antes da
  autenticação (ADR-0007_LL) e afrouxaria o isolamento (ADR-0012_LL).

## Depois do aceite

1. **ADR-0011:** nota de revisão na D3 apontando para este ADR.
2. **ADR-0015:** nota na D6.2.
3. **BACKLOG do LexPubli:**
   - tirar a PoC A;
   - se a D5 for aceita, abrir "Importar edital estruturado (provisório)",
     com a conferência no painel;
   - subir a prioridade do ADR-0010.
4. **BACKLOG do LexLearn:**
   - o parser do ADR-0013_LL §1 recebe os requisitos da D2 e a auditoria do
     ADR-0011 D5;
   - se a D5 for aceita, abrir "Exportar edital estruturado".
5. **`ARQUITETURA-DA-SUITE.md`:** revisar pela §9 dele se a D4 ou a D5 forem
   aceitas, porque as duas mudam o que cruza a fronteira.

## Fluxo (BPMN)

Desenho completo, com raias e as ADRs ao lado de cada passo, no quadro
"Fluxos BPMN da suíte Lex", página *Verticalização do edital*:
https://claude.ai/artifact/VXz1AraFXsff2JurZfiGoz

```mermaid
flowchart LR
  subgraph CUR["Curador (LexPubli)"]
    S((Edital publicado)) --> T1[Baixa o edital oficial e grava em /data/raw/editais/ com o sidecar<br/>ADR-0003 · ADR-0015 D5]
    T7[Importa pelo painel: lista branca<br/>ADR-0016 D5] --> T8[Confere e publica na vitrine<br/>ADR-0015 D5] --> E2(((Verticalizado no ar)))
  end
  subgraph SIS["LexLearn (sistema)"]
    T2[Busca o PDF na pasta, pull<br/>ADR-0012_LL] --> T3[Parser sem LLM<br/>ADR-0013_LL §1] --> G1{Entendeu tudo?}
    G1 -- sim --> T4[Grava o JSON versionado<br/>D2]
    E1(((Pronto para o itinerário)))
  end
  subgraph ADM["Administrador (LexLearn)"]
    T3b[Confirma o que ficou em precisa_confirmar] --> T4
    T5[Confere e aprova, uma vez só<br/>D1] --> G2{Concurso prioritário?<br/>D9 do ADR-0015}
    G2 -- sim --> T6[Exporta o pacote de vitrine: só campos da D3]
  end
  T1 -. PDF + sidecar .-> T2
  G1 -- não --> T3b
  T4 --> T5
  G2 -- não --> E1
  T6 -. pacote, levado por você .-> T7
```

Depois do ADR-0010, o pacote passa a ir pelo LexCorpus (D4), e a etapa
manual da D5 termina para a estrutura do edital.

