<!-- Arquivo:  docs/architecture/decisions/ADR-0020-perimetro-e-listas-de-bloqueio.md
     Função:   define o perímetro do portal público (Brasil por padrão, sem
               perder o Google) e as listas de bloqueio de IP, de domínio de
               e-mail e de e-mail, cada uma no lugar certo: a borda da
               Cloudflare ou a captura do LexPubli. -->

# ADR-0020: Perímetro Brasil e listas de bloqueio

- Status: **Proposto**
- Data: 2026-12-07
- Revisado: 2026-12-09 (D8: a proteção contra DDoS é a rede da Cloudflare,
  e todo serviço público do LexPubli passa por ela)
- Autor: Prof. Othon Luiz
- Relacionados: ADR-0006 (túnel da Cloudflare), ADR-0011 (o tráfego do
  Google é a porta de entrada), ADR-0017 (o LexPubli não tem conta),
  ADR-0018 (atendente no WhatsApp; o n8n recebe chamada de fora),
  SPEC-0002 (captura; limites; canais), SPEC-0005 (verificação de segurança;
  fases 4 e 6); no LexLearn, o ADR de cadastro e login, ainda não
  escrito (a ADR-0007 de lá trata da ingestão)

## Contexto

O portal vai abrir pelo túnel da Cloudflare (ADR-0006 §4). O público é
brasileiro: concurso público brasileiro, em português, para quem mora aqui.
O dono do produto quer um **perímetro Brasil**, em que o acesso de fora
dependa de autorização, e **listas de bloqueio** de IP, de domínio e de
e-mail.

Três fatos limitam o desenho:

1. **O Google rastreia a partir dos Estados Unidos.** Bloquear quem é de
   fora, sem exceção, tira o portal do Google, que é a porta de entrada do
   LexStudy (ADR-0011).
2. **Serviços de que dependemos chegam de fora:**
   - o botão "cancelar inscrição" do Gmail manda um POST a
     `/interesse/sair/` a partir de servidores do Google (RFC 8058,
     SPEC-0002);
   - leitores de RSS buscam o `novidades.xml` de servidores fora do país;
   - o Telegram e o WhatsApp buscam a página para montar a prévia do link
     postado nos canais (SPEC-0002 D12).
3. **O concorrente que raspa o radar** usa servidor ou proxy **no Brasil**.
   O perímetro por país não o detém.

E um fato de produto: **o LexPubli não tem conta de usuário** (ADR-0017
D5.4). Não há onde registrar quem foi "autorizado" a entrar de fora.

## Decisões

### D1: O perímetro fica na borda da Cloudflare, nunca no Django

País, provedor e lista de IPs se decidem antes de o pedido chegar ao
gpu01. O Django não sabe de país e não guarda lista de IP. A única
contagem por IP no portal continua sendo o limite da captura (SPEC-0002).

### D2: As regras da Cloudflare, nesta ordem

| # | Ação | Quando | Por quê |
|---|---|---|---|
| R1 | **Bloquear** | `ip.src in $lexpubli_bloqueio` | a lista de IPs e faixas (D4) |
| R2 | **Bloquear** | pedido de aviso vindo de fora: `http.request.method eq "POST" and starts_with(http.request.uri.path, "/interesse/") and not starts_with(http.request.uri.path, "/interesse/sair/") and not starts_with(http.request.uri.path, "/interesse/confirmar/") and ip.src.country ne "BR"` | ninguém de fora precisa pedir aviso de concurso brasileiro; é onde mora o abuso por e-mail |
| R3 | **Desafio gerenciado** | visitante de fora: `ip.src.country ne "BR" and not cf.client.bot` e fora das rotas livres (D3) | brasileiro no exterior ou de VPN passa; robô barato não |
| R4 | **Desafio gerenciado** | provedor de nuvem: `ip.src.asnum in {16509 14618 396982 8075 14061 24940 16276 31898 63949 51167} and not cf.client.bot` | quase ninguém navega de um data center; é de lá que vem a raspagem, do Brasil ou de fora |
| L1 | **Limite de requisições** | por IP, nas páginas do portal, sem contar `/static/` | contra a cópia em massa; o plano gratuito tem uma regra só |

- **Cabe no plano gratuito**, que tem 5 regras personalizadas (sem
  expressão regular) e 1 regra de limite: R1 a R4 usam 4, e sobra 1 para
  uma correção rápida.
- **Desafio, não bloqueio**, para quem só lê. O desafio é a página de
  verificação da Cloudflare: uma pessoa passa, um script simples não.
- Os ASNs de R4 são AWS, Google Cloud, Azure, DigitalOcean, Hetzner, OVH,
  Oracle, Linode/Akamai e Contabo. A lista se revê pelos eventos de
  segurança (D6).
- **O número do limite L1** sai da medição da primeira semana aberta, como
  a SPEC-0005 já prevê.
- `cf.client.bot` é a marca de **bot verificado** da Cloudflare (Googlebot,
  Bingbot e afins), que passa por R3, R4 e L1.

### D3: Rotas livres do desafio de país

Estas rotas não recebem o desafio de R3, porque quem as chama de fora é um
serviço, não uma pessoa:

- `/interesse/sair/`: o "cancelar inscrição" do Gmail. Sair da lista tem de
  funcionar de qualquer lugar, sempre;
- `/novidades.xml`, `/robots.txt`, `/sitemap.xml`;
- `/static/`.

As prévias do Telegram e do WhatsApp **têm de ser testadas** (SPEC-0005
6.14). Se a Cloudflare não as tratar como bot verificado e elas falharem,
abre-se uma exceção pelo agente do serviço, só nas páginas de concurso.

### D4: Três listas, cada uma no seu lugar

| Lista | Onde fica | Como entra um item | O que acontece |
|---|---|---|---|
| **IPs e faixas** | Cloudflare, lista `lexpubli_bloqueio` | à mão, a partir dos eventos de segurança ou de um abuso visto no log | bloqueado na borda (R1) |
| **Domínios de e-mail descartável** | `concursos/dados/emails_descartaveis.txt`, lista aberta da comunidade, atualizada por comando | automática | a captura recusa: "use um e-mail que você continue lendo" |
| **E-mails de quem abusou** | tabela no LexPubli, só com o **hash** do e-mail | à mão, pelo painel, com o motivo | a captura finge aceitar e não envia nada |

- **Só o hash.** O hash é HMAC-SHA256 do e-mail normalizado, com uma chave
  própria (`LEXPUBLI_CHAVE_BLOQUEIO`), separada da `SECRET_KEY` para que
  trocar uma não apague a outra. O portal reconhece o e-mail sem guardá-lo.
- **A captura não revela o bloqueio.** O e-mail bloqueado recebe a mesma
  página de "confirme no seu e-mail" de sempre, como já acontece com quem
  passa do limite (SPEC-0002). Quem abusa não descobre que foi bloqueado.
- **Revisão anual.** Um bloqueio de e-mail vale 12 meses e então cai, a
  menos que seja renovado com novo motivo.
- O domínio descartável **não** vai para a lista de hashes: ele é público e
  a lista é de terceiros.

### D5: LGPD

- A lista de hashes é tratamento de dado pessoal com outra finalidade:
  **prevenir abuso**, por legítimo interesse (LGPD, art. 7º, IX). Ela não
  conflita com o "apagado em 30 dias", porque não guarda o endereço, e sim
  um hash que só serve para reconhecer.
- A política de privacidade (`/privacidade/`) ganha um parágrafo: o que é
  guardado (o hash), para quê, por quanto tempo (12 meses) e como contestar
  (o contato da política).
- Os IPs bloqueados ficam na Cloudflare, que já processa o IP de todo
  visitante como operadora do túnel.

### D6: Revisão semanal no primeiro mês

Nas quatro primeiras semanas abertas, uma vez por semana, olhar os eventos
de segurança da Cloudflare:

- quantos desafios R3 e R4 foram resolvidos (gente de verdade) e quantos
  não (robô);
- se algum bot verificado ou serviço que usamos caiu numa regra;
- se aparece outro ASN que raspa.

Os ajustes (ASN novo, número do L1, rota livre nova) entram nesta ADR, com
a data.

### D7: Acesso de fora "com plano ou autorização" é do LexLearn

No LexPubli não há conta para autorizar. A "autorização" de quem lê de fora
é passar no desafio, e o pedido de aviso de fora não existe (R2).

O acesso de fora condicionado a plano ou autorização faz sentido no
**LexLearn**, que terá login (ADR ainda não escrito): um aluno autenticado de um
plano dado entra de qualquer país. Fica como proposta para aquela ADR, não
decidida aqui.

### D8: A proteção contra DDoS é a Cloudflare; todo serviço público passa por ela

O LexPubli não tem scrubbing center próprio nem contratado. Esse papel é da
**rede da Cloudflare**: o tráfego chega primeiro a ela, que absorve e filtra
ataques volumétricos (camadas 3, 4 e 7) antes de o pedido seguir pelo túnel.
No plano gratuito essa proteção vem sem limite de volume. As regras de D2
cuidam do abuso de baixo volume (raspagem, captura); o DDoS fica com a
borda.

Isso só vale para o que passa pela Cloudflare. Por isso:

- **Nenhum serviço do LexPubli recebe conexão direta da internet.** O
  portal sai pelo túnel (ADR-0006 §4), o MikroTik não tem DNAT para a VLAN
  20, e o IP de origem não é público. O painel e o `/webhooks/` continuam
  fora do túnel (ADR-0006 §4).
- **Todo serviço público novo entra pela Cloudflare**, por túnel ou por DNS
  com proxy ligado, antes de ir ao ar. O primeiro caso é o **n8n do
  atendente** (ADR-0018), que roda na VM de agentes (ADR-0019 D2): a Meta
  chama o webhook dele de fora, e ele entra pelo mesmo túnel de saída.
- **Serviço que só sai não precisa de borda.** O envio de e-mail e as
  chamadas às fontes partem da VM; não há porta para atacar.
- **Sob ataque, a alavanca é a borda.** O modo "Estou sob ataque" da
  Cloudflare (desafio para todo visitante) liga à mão e desliga quando
  passar. Nunca se abre porta ou DNAT no MikroTik para contornar a
  Cloudflare, nem em emergência: isso expõe a origem e anula a proteção
  dali em diante.
- **Se a Cloudflare ou o túnel caírem, o portal fica fora do ar.** É
  aceito: o portal é informativo, e a fonte oficial de cada concurso
  continua no ar. Não há caminho alternativo de publicação.

## Consequências

**Positivas.** A borda corta o grosso do ruído (varreduras de fora, robôs
de data center) antes de chegar ao gpu01. O Google, o Gmail, o RSS e os
canais continuam funcionando. Quem abusa da captura é barrado sem que o
portal guarde o e-mail dele.

**Negativas.** Brasileiro no exterior passa por um desafio a cada sessão.
As regras ficam no painel da Cloudflare, fora do git: precisam ser
copiadas para cá a cada mudança, senão a ADR e a borda divergem. A lista
de domínios descartáveis erra às vezes, em ambos os sentidos.

**Riscos.**
- **Uma regra errada derruba o SEO ou o "cancelar inscrição" sem aviso.**
  Mitigação: os testes 6.10 a 6.17 da SPEC-0005 a cada mudança de regra, e
  o Search Console conferido na D6.
- **O concorrente determinado passa** com proxy residencial brasileiro.
  Isso é aceito: o que se evita é a cópia barata e em massa. O radar
  continua público de propósito.
- **A Cloudflare é ponto único.** Fora do ar ela, fora do ar o portal (D8).
  Aceito pelo porte do projeto; um segundo fornecedor de borda não se
  justifica agora.
- **Um serviço público sobe fora da borda** e fica exposto sem proteção
  contra DDoS. Mitigação: D8 como condição para ir ao ar, e o nmap das
  portas da casa (SPEC-0005, fase 4) refeito a cada serviço novo.

## Alternativas consideradas

- **Bloquear tudo de fora do Brasil.** Mais simples, mas tira o portal do
  Google e quebra o "cancelar inscrição" do Gmail. Rejeitada.
- **Geolocalizar no Django** com uma base de IP por país. Mais uma base
  para manter, decide depois de o pedido já ter chegado ao gpu01, e o
  `Cf-Connecting-Ip` já vem com o país resolvido na borda. Rejeitada (D1).
- **Guardar o e-mail bloqueado em claro.** Mais fácil de revisar no painel,
  mas é guardar o dado de quem pediu para sair, contra a política de 30
  dias. Rejeitada (D4, D5).
- **Captcha em todo formulário.** O campo-armadilha, o limite por IP e por
  e-mail, R2 e a lista de descartáveis cobrem o abuso conhecido. Fica para
  quando a medição mostrar abuso que passe por eles.

## Ordem de implementação

1. Lista `lexpubli_bloqueio` vazia e regras R1 a R4 na Cloudflare, já com
   as rotas livres (D3). No plano gratuito não existe regra "só registrar"
   (a ação Log é do Enterprise), por isso R3 e R4 entram como **desafio**,
   que não bloqueia ninguém de vez, e os testes 6.10 a 6.17 da SPEC-0005
   rodam **no mesmo dia** em que as regras forem ligadas.
2. Uma semana olhando os eventos de segurança (D6).
3. L1, com o número medido nessa semana.
4. No LexPubli: a lista de descartáveis e o comando que a atualiza; a
   tabela de hashes com a ação no painel; o parágrafo na política de
   privacidade.
5. Revisão semanal no primeiro mês (D6).
