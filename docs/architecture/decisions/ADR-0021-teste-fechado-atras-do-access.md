<!-- Arquivo:  docs/architecture/decisions/ADR-0021-teste-fechado-atras-do-access.md
     Função:   define a fase de teste fechado do portal: o túnel abre para
               lexpubli.com com o Cloudflare Access na frente, só para
               pessoas convidadas, antes da abertura pública da ADR-0020. -->

# ADR-0021: Teste fechado atrás do Cloudflare Access

- Status: **Aceito**
- Data: 2026-12-09
- Revisado: 2026-12-11 (D5: verificação de cada rodada, sessão de 24 h e
  Revoke ao fim)
- Autor: Prof. Othon Luiz
- Relacionados: ADR-0006 (túnel de dentro da VM), ADR-0020 (perímetro da
  abertura pública), SPEC-0002 (captura), SPEC-0005 (verificação); no
  LexLearn, ADR-0017 (o mesmo desenho para `lexlearn.lexpubli.com`)

## Contexto

O dono do produto quer mostrar o portal a pessoas escolhidas e confiáveis,
com a captura de e-mail ligada, e colher a opinião delas antes de abrir ao
público. Sem o túnel, ninguém de fora chega ao portal, e os links dos
e-mails (confirmação e saída) apontam para `localhost`.

## Decisões

### D1: O túnel abre com o Access na frente do site inteiro

`lexpubli.com` e `www.lexpubli.com` passam pelo túnel da VM (ADR-0006 §4),
com uma aplicação do Cloudflare Access que cobre todo o domínio. Entra só
quem está na lista de e-mails convidados, com código de uso único por
e-mail. O painel e o `/webhooks/` continuam 404 pelo túnel.

### D2: O que vale na fase de teste

- `LEXPUBLI_BASE_URL=https://lexpubli.com` e `LEXPUBLI_HTTPS=1`: os links
  dos e-mails abrem para quem foi convidado.
- A captura pode ser ligada (SPEC-0002), com o envio pelo Resend.
- As regras R1 a R4 da ADR-0020 ficam para a abertura pública. Sem índice
  no Google nesta fase.
- O "cancelar inscrição" de um clique do Gmail não atravessa o Access; o
  link de saída do corpo do e-mail funciona.

### D3: Opinião dos convidados fora do portal

Um formulário do Google Forms, sem pedir e-mail; nome opcional. Nenhum
dado novo no banco do LexPubli.

### D4: Dados pessoais no teste

Os e-mails dos convidados entram no banco e, portanto, no dump do backup,
que ainda não é cifrado (SPEC-0005 A-13). Aceito para um grupo pequeno, que
é avisado no convite. Antes da abertura pública, o dump passa a ser cifrado.

### D5: Sessão, verificação e fim de rodada

A aplicação do Access tem sessão de 24 h. Uma rodada de teste só começa
depois que estes testes passam, e termina com **Revoke** nas sessões da
aplicação: tirar um e-mail da política não derruba a sessão que ele já tem.

| Teste | Como | Resultado esperado |
|---|---|---|
| Acesso anônimo | `lexpubli.com` e `www.lexpubli.com` numa aba anônima | Tela de login do Access |
| E-mail fora da lista | Pedir o código com um e-mail não convidado | O código não chega |
| Origem fechada | `curl -m 5` no IP público da casa, em `http` e `https`, de uma rede de fora | Timeout ou conexão recusada |
| Interno fechado | `/painel/` e `/webhooks/` pelo túnel | 404 |
| Logs | Zero Trust → Logs → Access | Os acessos permitidos e os bloqueados aparecem |

A origem fechada depende também do roteador: o `lexlearn-gw` tem, no
script versionado, um DNAT de 80/443 para o `gpu01` (LexLearn ADR-0010 D6),
que a LexLearn ADR-0017 tira.

## Consequências

- As fases 4 e 6 da SPEC-0005 rodam com o Access na frente; os testes de
  perímetro (6.10 a 6.17) ficam para a abertura pública.
- A abertura pública troca o Access pelas regras da ADR-0020; o mapa da
  suíte (§7, entrada pública) muda quando o túnel abrir.
