<!-- Arquivo:  docs/architecture/decisions/ADR-0017-escada-de-oferta-e-retencao-pela-trilha.md
     Função:   define como o candidato que escolhe um concurso vira cliente
               que fica meses: escada de oferta pelo momento do candidato,
               retenção pela trilha de carreira, chamada de venda em toda
               superfície e cadastro do aluno no LexLearn. Parte da vitrine
               da ADR-0015 e da captura da SPEC-0002. -->

# ADR-0017: Escada de oferta e retenção pela trilha de carreira

- Status: **Proposto**
- Data: 2026-11-28 (escrita fora do repositório como "ADR-0015")
- Revisado: 2026-12-03 (renumerada para 0017, porque a 0015 e a 0016 do
  repositório são outras decisões; alinhada à ADR-0015, à ADR-0016 e à
  SPEC-0002 revisadas em 02/12)
- Autor: Prof. Othon Luiz
- Módulo: LexStudy (ADR-0011: módulo do LexPubli)
- Relacionados: ADR-0002 (fonte oficial), ADR-0005 (fronteira com o
  LexLearn), ADR-0011 (LexStudy é módulo; condições para reavaliar),
  ADR-0012 (escopo por carreira), ADR-0015 (vitrine antes do edital),
  ADR-0016 (verticalização no LexLearn), ADR-0018 (atendente no WhatsApp),
  SPEC-0002 (captura; D9 a D12), SPEC-0004 (boletim); no LexLearn,
  ADR-0007_LL (cadastro, pagamento e autenticação) e ADR-0013_LL (itinerário)

## Contexto

A ADR-0015 resolve a **entrada**: a vitrine antes do edital, o "Teste seus
conhecimentos" e a captura no LexPubli. Falta o que vem depois: o produto
que o candidato compra e que o mantém pagando até a aprovação.

Referência observada em 28/11/2026: o funil de um economista que vende
"trilhas de aprendizado".

1. **Gancho semanal grátis** num canal emprestado (vídeo no Instagram),
   sempre sobre um assunto do momento.
2. **Canal próprio** no WhatsApp, em que só a equipe escreve.
3. **Escada em que o cliente se classifica:** "estou começando", "já
   invisto", "acesso vitalício". Cada degrau contém o anterior.
4. **Bônus e urgência:** aula ao vivo sobre o tema do momento; prazo de
   Black Friday.

O que retém nesse funil não são os cursos, que são compra única. É o degrau
de cima: 12 meses de comunidade com encontro mensal.

No nosso caso há uma diferença de natureza: quase ninguém é aprovado no
primeiro concurso que presta. Um plano que termina no dia da prova perde o
cliente justamente quando ele mais precisa continuar.

## Decisões

### D1: A unidade de retenção é a trilha de carreira, não o concurso

O candidato entra por um concurso, mas o que ele assina é a **trilha**
(Rede Federal, fiscal e controle, jurídica; ADR-0012). O próximo concurso da
mesma carreira já está incluído. A prova deixa de ser o ponto natural de
cancelamento.

### D2: Escada pelo momento do candidato

| Degrau | Nome provisório | Conteúdo | Onde | Depende de |
|---|---|---|---|---|
| 0 | Grátis | página do concurso, vitrine e amostras, aviso, boletim, canais | LexPubli | ADR-0015, SPEC-0002, SPEC-0004 |
| 1 | "Vou fazer este" | edital verticalizado com incidência e plano até a prova | LexLearn | ADR-0016, ADR-0013_LL, ADR-0010 (incidência) |
| 2 | "Estou estudando" | questões no padrão da banca e simulados | LexLearn | acervo e geração (ADR-0012_LL) |
| 3 | "Até a aprovação" | a trilha inteira por 12 meses, com o relatório mensal (D4) | LexLearn | degraus 1 e 2 |

- Cada degrau contém o anterior. O candidato escolhe o seu; nada de
  questionário de perfil.
- Os degraus pagos ficam **todos no LexLearn**. O LexPubli só leva até eles,
  por link (ADR-0005).
- Nenhum degrau pago é anunciado antes de ter o que entregar. Até lá, o
  "comprar" é a lista de espera da SPEC-0002 D11.

### D3: Urgência só a partir do calendário real

Não se inventa escassez (Black Friday, "últimas vagas", contagem falsa). A
urgência é a do concurso: inscrição que fecha, prova daqui a X dias, edital
publicado. Ela vem do banco, com link oficial (ADR-0002), e por isso não
gasta credibilidade.

### D4: O "encontro mensal" é um relatório, não uma live

Não há aulas ao vivo. O equivalente da comunidade é um **relatório mensal da
trilha** para o degrau 3: o que mudou nos concursos da carreira, o que as
bancas cobraram nas provas do mês e o que vem a seguir. É gerado dos dados e
revisado por uma pessoa antes do envio, como o boletim (SPEC-0004 D4).

### D5: Funil de venda (decidido pelo dono do produto em 28/11/2026)

**D5.1 Toda superfície tem chamada de venda.** O objetivo do LexStudy é
vender os produtos. Cada página, e-mail e mensagem leva uma chamada para a
trilha, para a lista de espera ou para os canais. A chamada vem **depois**
da informação oficial: no boletim, ao pé (SPEC-0004); na página do concurso,
depois do conteúdo.

**D5.2 Os canais divulgam; a conversa individual vende.**
- O **canal** do WhatsApp e o do Telegram (SPEC-0002 D12) levam a novidade e
  a oferta a quem segue. **Canal, nunca grupo**: num grupo, o telefone de
  cada pessoa fica visível para todas as outras.
- A **venda conversada** é individual: quem marcou "Quero receber contato
  pelo WhatsApp" (SPEC-0002 D9 e D10) ou quem escreve para o número do
  projeto. Esse atendimento é o da ADR-0018.

**D5.3 A captura do LexPubli serve à publicidade, com consentimento
próprio.** Os e-mails do LexPubli servem a ofertas só para quem marcou a
caixa de publicidade (SPEC-0002 D9; SPEC-0004 D9). A confirmação da captura
e a do boletim mostram os links dos canais.

**D5.4 O cadastro do aluno é no LexLearn.** Quem compra tem conta no
LexLearn, quando ela existir (ADR-0007_LL). O LexLearn pode mandar e-mail de
oferta aos seus alunos, com o consentimento dele, e link para o LexPubli
quando a trilha tiver novidade: link, não evento (ADR-0005).

Com isso a conta no LexPubli fica descartada. O módulo não ganha usuário
autenticado nem receita, e a ADR-0011 não precisa ser reaberta por isso.

### D6: Pendências antes do primeiro degrau pago

**P1: o cadastro do LexLearn na internet.** A ADR-0011 rejeitou superfície
pública no núcleo, e o LexLearn fica atrás do perímetro (ADR-0012_LL,
ADR-0014_LL). Cadastro, pagamento e autenticação são da ADR-0007_LL. Ela
precisa dizer onde o cadastro roda (por exemplo, um front público separado
do núcleo) e onde fica o pagamento (no LexLearn ou numa plataforma externa).

**P2: as listas não se misturam.** A lista do LexPubli e a do LexLearn
ficam separadas. Nenhum e-mail ou telefone passa de um sistema para o outro
sem o consentimento do titular para isso.

## Consequências

**Positivas.** A retenção segue a carreira do candidato, que é como ele
estuda e presta concursos. O LexPubli continua sem conta e sem pagamento: o
funil inteiro sai dele por link. A escada deixa explícito o que falta para
cobrar.

**Negativas.** Não há receita até a ADR-0007_LL existir. O degrau 3 promete
12 meses e precisa de concursos suficientes na trilha; isso depende da
medição da ADR-0012. A venda individual pelo WhatsApp é trabalho recorrente
até a ADR-0018 entrar.

**Riscos.** Com chamada de venda em tudo, o portal pode parecer cursinho e
perder a credibilidade que sustenta o boletim. Mitigação: D3, a chamada
sempre depois da informação (D5.1) e conteúdo só com fonte oficial
(ADR-0002).

## Ordem de implementação

1. Degrau 0: SPEC-0002 e SPEC-0004 no ar, com as caixas de publicidade e os
   links dos canais.
2. Canais do WhatsApp e do Telegram da trilha Rede Federal.
3. ADR-0007_LL: cadastro, pagamento e onde roda (P1).
4. Degrau 1, quando a ADR-0016 e o plano da ADR-0013_LL estiverem no ar.
5. Degraus 2 e 3, quando o acervo da banca da trilha existir no LexLearn.
