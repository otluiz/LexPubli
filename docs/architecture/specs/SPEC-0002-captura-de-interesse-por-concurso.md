# SPEC-0002 — Captura de interesse por concurso

- **Status:** aceita em 2026-12-04 pelo dono do produto, com a D13
- **Data:** 2026-11-10
- **Revisada:** 2026-12-02 (D8 a D12: captura depois do "Teste seus conhecimentos", telefone opcional, canais de WhatsApp e Telegram; ADR-0015 D8 revisada)
- **Substitui:** a versão anterior da SPEC-0002 ("Home do LexPubli" / "Caminho de conversão do portal"), que está na `main` e deve ser removida no mesmo commit.
- **Relacionadas:** ADR-0005 (fronteira LexPubli × LexLearn), ADR-0013_LL (itinerário de estudos a partir do edital), ADR-0015 (vitrine antes do edital; D4 e D8 revisadas em 02/12), ADR-0016 (pacote de vitrine), SPEC-0003 (visual da home, a escrever), SPEC-0004 (boletim semanal)

---

## 1. Problema

O portal já traz gente de fora. Quem busca "concurso Sefaz AL 2026" no Google cai numa `ConcursoPage` específica, lê o que o radar encontrou, e vai embora. Não fica nada: nem para o visitante, que precisa voltar manualmente para saber se o edital saiu, nem para o projeto, que não sabe quem esteve ali nem por qual concurso.

O bloco de chamada atual (`_chamada_lexlearn.html`) tenta resolver isso com um botão "Começar a estudar" apontando para o LexLearn. Isso não funciona hoje por um motivo simples: o LexLearn não tem cadastro nem página de entrada. Quem clica cai num painel que não o recebe. A promessa do botão é maior do que o produto do outro lado consegue cumprir.

## 2. Correção de rumo registrada

A versão anterior desta spec propunha criar uma `EstudarPage` nova, a partir da leitura equivocada de que o portal não tinha home. O portal tem home: é a `ConcursosIndexPage`, servida por `concursos_index_page.html`.

Fica o registro, porque o erro é do tipo que se repete: **ausência de arquivo com o nome esperado não é ausência da função.**

## 3. Decisões

### D1 — Nenhuma página nova

O formulário de interesse vive dentro da `ConcursoPage`, num bloco ao fim do conteúdo. Não se cria `EstudarPage` nem `AcompanharPage`.

Razão: a página de detalhes do concurso já existe e já é onde a pessoa está quando o interesse aparece. Uma página intermediária só adiciona um clique entre a vontade e a ação.

### D2 — A promessa é aviso, não estudo

O bloco pede e-mail para **avisar quando aquele concurso mudar de status** — edital publicado, inscrições abertas, data de prova confirmada.

Razão: é o que o portal já sabe fazer. O radar monitora 180 fontes e detecta mudança; avisar por e-mail é consequência direta disso, não produto novo. "Estudar" é uma decisão do aluno e exige um produto que ainda não recebe ninguém.

### D3 — Segunda intenção, opcional e menor

Abaixo do campo de e-mail, uma caixa de seleção desmarcada por padrão: *"Quando o LexLearn abrir para este concurso, quero saber."*

Razão: é instrumento de medida antes de ser funil. A proporção entre quem deixa e-mail e quem marca a caixa é a demanda real pelo LexLearn, medida com gente que chegou sozinha atrás de um concurso específico — o público mais qualificado que o projeto tem. Essa proporção decide se a landing do LexLearn vale o esforço, e a lista de espera já sai pronta.

### D4 — Nada nos cartões da lista

Os cartões da home não ganham botão nem formulário. O convite aparece só na página do concurso.

Razão: a home é um índice. Dezesseis chamadas para ação numa lista não convertem dezesseis vezes mais; poluem.

### D5 — O botão global muda de rótulo

Em `_chamada_lexlearn.html`, "Começar a estudar" passa a "Conhecer o LexLearn", e o bloco descreve o produto em vez de convidar a usá-lo.

Razão: enquanto não houver cadastro do outro lado, o rótulo deve descrever o que o clique faz de verdade. O link permanece — quem quiser ver, vê.

### D6 — Captura não vai ao ar sem disparo

O formulário só é publicado quando o envio do aviso existir e estiver testado. Até lá, o código pode estar na `main`, mas atrás de uma chave de funcionalidade desligada.

Razão: coletar e-mail prometendo aviso e não avisar é pior do que não coletar. Queima a lista e a confiança de uma vez só, e as duas são difíceis de reconstruir.

### D7 — Consentimento com confirmação dupla

O e-mail só entra na lista depois que a pessoa confirma por link enviado. O registro guarda data e hora do consentimento, e todo aviso leva link de descadastro em um clique, sem login.

Razão: base legal da LGPD é o consentimento (art. 7º, I), e consentimento precisa ser demonstrável. Confirmação dupla também protege contra inscrição de terceiros em endereço alheio.

### Revisão de 02/12: a captura depois do "Teste seus conhecimentos"

O ADR-0015 D8 revisado põe a captura também no fim das amostras: o candidato
responde as questões publicitárias, vê o resultado e recebe o convite. As
decisões abaixo estendem esta spec para esse ponto. D1 a D7 continuam
valendo, inclusive a confirmação dupla (D7) e o "não vai ao ar sem disparo"
(D6).

### D8 — Dois pontos de entrada, um formulário

O mesmo bloco de captura aparece em dois lugares da `ConcursoPage`: no fim do
conteúdo, como hoje, e depois do resultado do "Teste seus conhecimentos". O
registro guarda **de onde veio** (`origem`), para medir qual dos dois
converte.

As respostas às amostras **não são gravadas**. O resultado aparece na tela e
some com ela.

Razão: um formulário só, com uma regra de consentimento só. Dois formulários
divergem com o tempo.

### D9 — Consentimento por finalidade

Cada promessa tem a sua caixa, **todas desmarcadas por padrão**, e cada uma
grava data e hora do consentimento:

| Caixa | Finalidade | Campo |
|---|---|---|
| (a de hoje, implícita no envio) | aviso de mudança de status do concurso | `confirmado_em` (D7) |
| "Quando o LexLearn abrir para este concurso, quero saber" | lista de espera, que também responde ao "comprar" enquanto não houver produto (D11) | `intencao = AVISO_E_ESTUDO` (D3) |
| "Quero receber novidades e ofertas por e-mail" | publicidade | `consente_publicidade_em` |
| "Quero receber contato pelo WhatsApp" | contato individual no lançamento | `consente_whatsapp_em` + `telefone` |

Cada consentimento tem descadastro próprio em um clique, sem login. Sair da
publicidade não tira a pessoa do aviso do concurso, nem o contrário.

Razão: a LGPD exige finalidade determinada (art. 6º, I) e consentimento para
cada uma. Uma caixa única "aceito receber comunicações" não demonstra nada.

### D10 — Telefone só com finalidade e só quando houver quem contate

- O telefone é **opcional** e só aparece junto da caixa do WhatsApp. Sem a
  caixa marcada, o campo não é enviado nem gravado.
- O telefone é dado pessoal guardado no **lado exposto** (a VM do portal).
  Por isso entra só o necessário: o número, sem nome e sem outros dados.
- **Mesma regra da D6:** o campo de telefone só vai ao ar quando existir o
  contato que ele promete, ou seja, alguém ou algo que de fato mande a
  mensagem no lançamento. Antes disso, fica atrás de uma chave própria,
  `LEXPUBLI_CAPTURA_TELEFONE`.

Razão: minimização (LGPD art. 6º, III). Telefone guardado sem uso é risco sem
retorno.

### D11 — "Comprar" diz o que faz

O botão de compra leva ao LexLearn. **Enquanto o LexLearn não tiver cadastro e
pagamento**, ele não diz "comprar": vira a caixa da lista de espera da D3
("quero saber quando abrir").

Razão: a mesma da D5. O rótulo não promete mais do que o outro lado entrega.

### D12 — WhatsApp e Telegram por **canal**, por link, e nunca grupo

- A página oferece dois links: o **canal do WhatsApp** e o **canal do
  Telegram**. O Telegram fica como alternativa para quem não quer mais um
  WhatsApp.
- **Canal, e não grupo.** Num canal, quem segue não vê os outros seguidores e
  ninguém recebe o número de ninguém. Num grupo, o telefone de cada pessoa
  fica visível para todas as outras: é exposição de dado pessoal feita pela
  própria plataforma, e atrai spam e golpe com a marca do projeto.
- **Entrar num canal não passa pelo LexPubli.** A pessoa clica no link e
  segue o canal no aplicativo dela. O portal **não coleta nem grava** nada
  para isso. A caixa do WhatsApp da D9 é outra coisa: contato individual,
  que exige o número.
- Um **grupo de discussão** (WhatsApp ou Telegram) fica fora desta spec.
  Exige moderação, regras e uma decisão sobre a exposição dos membros.

Razão: o canal entrega a novidade sem que o projeto precise guardar dado
nenhum. É a forma mais barata e mais segura de estar no aplicativo que o
candidato já usa.

### D13 — O formulário fica logo abaixo do resumo (04/12)

Revisa a D1 e a D8 só na posição: o bloco sai do fim do conteúdo e vai para
logo abaixo do resumo do concurso. Depois do envio, uma segunda página pede a
confirmação por e-mail e mostra os links dos canais (D12) e, quando existirem,
os das redes sociais. Link sem endereço configurado não aparece. Continua
canal, nunca grupo (D12), e nada nos cartões da home (D4).

Razão: no fim da página pouca gente chega ao pedido. Canal em vez de grupo foi
reafirmado pelo dono do produto em 04/12.

### D14 — Ajustes da implementação (04/12)

- O pedido não confirmado fica em `PedidoInteresse`, fora da lista, e é apagado
  em 7 dias. `Interesse` só tem quem confirmou.
- O link do e-mail abre uma página com o botão "Confirmar": antivírus de e-mail
  abre links sozinho, e isso não é consentimento.
- Nenhuma URL leva o e-mail, porque o servidor registra as URLs no log.
- A questão do §7 foi resolvida por pessoa (`estado_avisado`), gravado depois
  do envio. O aviso também sai quando o radar acha um documento mais forte.
- `origem` (D8), `telefone` e os campos do WhatsApp (D10) entram quando
  existirem o "Teste seus conhecimentos" e quem faça o contato.

### D15 — O que alimenta o canal (04/12)

- Cada mudança de um concurso vira uma `Novidade`, pela mesma regra do aviso
  por e-mail. Dela saem o RSS (`/novidades.xml`), o post automático no canal do
  Telegram e o texto que o curador cola no canal do WhatsApp (painel), que não
  tem API oficial de postagem.
- Só conteúdo do próprio portal, com link para a página e a fonte oficial.
- A primeira rodada registra o que já está no ar sem postar. Depois, até 5
  posts por rodada, e nada com mais de 3 dias.
- O robô só publica: não lê nem guarda dado de quem segue o canal (D12).

---

## 4. Modelo de dados

Novo modelo em `concursos/models.py`:

| campo | tipo | observação |
|---|---|---|
| `email` | `EmailField` | normalizado em minúsculas |
| `concurso` | `FK(ConcursoPage, on_delete=CASCADE)` | `related_name="interesses"` |
| `intencao` | `CharField(choices)` | `AVISO` ou `AVISO_E_ESTUDO` |
| `token` | `UUIDField` | usado na confirmação e no descadastro |
| `criado_em` | `DateTimeField(auto_now_add=True)` | |
| `confirmado_em` | `DateTimeField(null=True)` | nulo = ainda não confirmado |
| `descadastrado_em` | `DateTimeField(null=True)` | nulo = ativo |

Campos acrescentados pela revisão de 02/12 (D8 a D10):

| campo | tipo | observação |
|---|---|---|
| `origem` | `CharField(choices)` | `PAGINA` (fim do conteúdo) ou `TESTE` (depois das amostras) |
| `consente_publicidade_em` | `DateTimeField(null=True)` | nulo = não consentiu |
| `publicidade_descadastrada_em` | `DateTimeField(null=True)` | descadastro só da publicidade |
| `telefone` | `CharField(null=True)` | só com `consente_whatsapp_em`; formato E.164 |
| `consente_whatsapp_em` | `DateTimeField(null=True)` | nulo = não consentiu; sem ele, `telefone` fica nulo |
| `whatsapp_descadastrado_em` | `DateTimeField(null=True)` | descadastro só do WhatsApp; apaga o `telefone` |

Restrição de unicidade em `(email, concurso)`. Reinscrição no mesmo concurso atualiza o registro existente em vez de criar outro.

Registros não confirmados há mais de 7 dias são removidos por rotina de limpeza — não viram lista.

## 5. Escopo

Dentro:

1. Modelo `Interesse` e migração.
2. Bloco de formulário na `ConcursoPage`, atrás da chave `LEXPUBLI_CAPTURA_INTERESSE`.
3. Fluxo de confirmação: e-mail com link, página de confirmação, página de descadastro.
4. Detecção de mudança de status da `ConcursoPage` e disparo do aviso aos confirmados.
5. Proteção contra robô: campo-armadilha oculto e limite por IP. Sem serviço externo — vale a premissa local-first.
6. Rótulo do bloco global (D5).
7. Remoção da versão anterior desta spec.
8. (02/12) O bloco de captura também depois do resultado das amostras, com `origem`.
9. (02/12) As caixas de consentimento da D9, cada uma com descadastro próprio.
10. (02/12) O campo de telefone atrás de `LEXPUBLI_CAPTURA_TELEFONE` (D10).
11. (02/12) Os links dos canais de WhatsApp e Telegram (D12).

Fora:

- Visual da home, cabeçalho, radar vivo, alternância de tema — **SPEC-0003**.
- Landing e cadastro do LexLearn — depende do número que D3 produzir.
- Envio em massa, segmentação, qualquer coisa parecida com ferramenta de marketing. **Revisão de 02/12:** esta spec coleta o consentimento para publicidade (D9), mas o **envio** da publicidade é decisão à parte, provavelmente junto da SPEC-0004.
- Criação e operação dos canais de WhatsApp e Telegram: a spec só põe os links.
- Grupo de discussão (D12).
- Painel de métricas. Por ora, consulta no `shell` resolve.

## 6. Critérios de aceite

1. Visitante deixa e-mail na página de um concurso, recebe link, confirma, e o registro aparece com `confirmado_em` preenchido.
2. Mudança de status do concurso dispara aviso a todos os confirmados daquele concurso, e a ninguém mais.
3. Link de descadastro funciona sem login e em um clique.
4. Mesmo e-mail no mesmo concurso duas vezes não cria dois registros.
5. Envio com o campo-armadilha preenchido é descartado em silêncio.
6. Com a chave desligada, nenhum vestígio do formulário aparece no HTML servido.
7. Nenhum comentário de template ou referência a ADR vaza para a página — o teste de regressão de 10/11 cobre isso e deve continuar verde.
8. A `ConcursosIndexPage` segue sem chamada para ação nos cartões.
9. (02/12) Um registro vindo do "Teste seus conhecimentos" grava `origem = TESTE`, e nenhuma resposta às amostras é gravada.
10. (02/12) Com só a caixa de aviso marcada, os campos de publicidade, WhatsApp e telefone ficam nulos.
11. (02/12) Com a caixa do WhatsApp desmarcada, um telefone enviado é descartado e não é gravado.
12. (02/12) Descadastrar do WhatsApp apaga o `telefone`; descadastrar da publicidade não afeta o aviso do concurso.
13. (02/12) Com `LEXPUBLI_CAPTURA_TELEFONE` desligada, o campo de telefone não aparece no HTML servido.
14. (02/12) Os links dos canais apontam para **canais**, e a página não grava nada quando alguém clica neles.

## 7. Questão em aberto para a implementação

Detectar mudança de status exige saber o estado anterior. A `ConcursoPage` guarda o status atual, não o histórico. Duas saídas, a decidir na implementação:

- sinal `pre_save` comparando com o valor em banco antes de gravar;
- campo `status_notificado` na própria página, atualizado depois do disparo.

A segunda é mais feia e mais robusta: sobrevive a falha de envio no meio do caminho, porque o que marca o aviso como entregue é o registro, não o momento da gravação.

## 8. Riscos

**O número de D3 vem baixo.** É informação, não fracasso — e custa pouco para obter. Melhor descobrir com cem visitantes reais do que depois de construir a landing.

**Entrega de e-mail.** Domínio novo, remetente novo, e-mail transacional: há chance de cair em caixa de spam e nunca se saber. Mitigação: SPF, DKIM e DMARC configurados antes de ligar a chave, e um teste real com endereços de provedores diferentes.

**Telefone no lado exposto (02/12).** A VM do portal é a que está na internet. Um vazamento ali expõe números de telefone, que é incidente a comunicar pela LGPD. Mitigação: D10 (só com finalidade, só o número, apagado no descadastro), e o telefone fica fora de qualquer exportação ou log.

**A chave fica desligada por tempo indeterminado** e o código apodrece sem uso. Mitigação: D6 define a ordem — disparo primeiro, captura depois; não se faz a captura antes.
