<!-- Arquivo:  docs/architecture/specs/SPEC-0005-verificacao-de-seguranca-antes-de-abrir.md
     Função:   roteiro de verificação de segurança do portal antes de abrir
               o túnel para o público, e a cada versão grande depois disso:
               o que testar, com que comando, o que se espera e onde se
               registra cada achado. -->

# SPEC-0005: Verificação de segurança antes de abrir

- Status: Rascunho
- Data: 2026-12-06
- Autor: Prof. Othon Luiz
- Relacionados: ADR-0005 (fronteira com o LexLearn), ADR-0006 (isolamento
  físico; túnel da Cloudflare), SPEC-0002 (captura; limites por IP e por
  e-mail), SPEC-0004 (boletim), ADR-0020 (perímetro e listas de
  bloqueio), `concursos/middleware.py`
  (`EntradaPublicaMiddleware`, `CabecalhosSegurancaMiddleware`)

## Contexto

O portal vai sair do Tailscale para a internet, pelo túnel da Cloudflare
(ADR-0006 §4). O que já existe, conferido no código em 06/12/2026:

- **Pelo túnel**, o painel (`/painel/`) e o `/webhooks/` respondem 404, e
  http vira https. O pedido é reconhecido como público pelo cabeçalho
  `Cf-Connecting-Ip`, que a Cloudflare põe e o visitante não consegue tirar.
- **CSP restrita** nas páginas públicas: nenhum script, nada de terceiros.
  Também `X-Frame-Options: DENY`, `nosniff` e HSTS com `LEXPUBLI_HTTPS=1`.
- **O portal só escuta em `127.0.0.1`** no gpu01 (porta 8190). A imagem roda
  como usuário sem privilégio (uid 10001), e o painel só aceita PDF.
- **Captura** limitada a 10 pedidos por IP e 3 por e-mail por hora.
- **Política de privacidade**: quem sai de todas as listas é apagado em 30
  dias.

**Contra quem nos preparamos:**

| Quem | Quer | Onde mira |
|---|---|---|
| Invasor oportunista | servidor para minerar, espalhar spam, chegar ao resto da casa | painel, webhook, dependências velhas, portas abertas |
| Abusador da captura | mandar e-mail de confirmação a terceiros em nosso nome; queimar o domínio | `/interesse/` |
| Concorrente | copiar o radar inteiro, que é o ativo do negócio | raspagem em massa das páginas e do feed |
| Curioso com a lista | e-mails e telefones dos interessados (LGPD) | banco, backups, logs, `/documents/` |

## Objetivo

Uma rodada completa deste roteiro, com cada achado registrado e decidido
(corrigir, aceitar ou falso positivo), **antes** de o túnel ficar público.
Depois, a mesma rodada a cada versão grande e, no mínimo, a cada trimestre.

## Fora do escopo

- Pentest contratado de terceiros: fica para quando houver receita ou
  cadastro de aluno (ADR-0007_LL).
- O LexLearn e o LexCorpus: cada um terá a sua rodada.
- DefectDojo: entra quando a rodada virar rotina de CI. Os relatórios desta
  spec já saem em formatos que ele importa (ZAP, Trivy, Bandit, Semgrep,
  Gitleaks).

## Restrições

- **O ativo (varredura agressiva) nunca roda contra a produção.** Ele manda
  centenas de POSTs a `/interesse/`, o que geraria pedidos e e-mails de
  confirmação reais. Ativo só contra uma cópia local, com um servidor de
  e-mail que não existe (fase 5b). Contra a produção, só o modo passivo.
- **Os relatórios não entram no repositório**, porque descrevem as falhas.
  Ficam em `~/Workspace/Lex/ops-pendentes/seguranca/AAAA-MM-DD/`, fora do
  git. Neste arquivo vai só a tabela de achados, sem o detalhe explorável.
- Só se testa o que é nosso: o domínio do portal e o gpu01.

## Roteiro

Antes de começar, defina as variáveis no notebook:

```bash
export DOMINIO=<domínio público do portal>          # ex.: lexpubli.com.br
export RODADA=~/Workspace/Lex/ops-pendentes/seguranca/$(date +%F)
mkdir -p "$RODADA" && cd ~/Workspace/Lex/LexPubli && git checkout main && git pull
git log -1 --format='%h %s' | tee "$RODADA/commit-testado.txt"
```

### Fase 1: código e dependências (notebook, sem rede com o portal)

```bash
pip install -q pip-audit bandit semgrep
pip-audit -r requirements.txt -f json -o "$RODADA/pip-audit.json"; pip-audit -r requirements.txt
bandit -r concursos lexpubli -x tests -ll -f json -o "$RODADA/bandit.json"; bandit -r concursos lexpubli -x tests -ll
semgrep --config p/django --config p/python --config p/secrets --json -o "$RODADA/semgrep.json" .
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:latest detect --source /repo -v \
  --report-format json --report-path /repo/gitleaks.json; mv gitleaks.json "$RODADA/"
```

Espera-se: nenhuma dependência com vulnerabilidade conhecida sem decisão;
nenhum segredo no **histórico** do git, não só na versão atual.

### Fase 2: imagem e configuração dos containers (gpu01)

Desde 08/12 o LexPubli roda na VM `lexpubli` (ADR-0006, fase 1): as fases 2, 3
e 7 rodam nela (`ssh otluix@172.16.20.10` a partir do gpu01), com `</dev/null`
em cada `docker compose exec` quando o script vai por `bash -s`. Na fase 7, os
alvos são o gateway `172.16.20.1`, o gpu01 `172.16.10.40`, o backup, o
MikroTik e a VM `coleta`.

```bash
ssh lexlearn-gpu-malha 'docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
  aquasec/trivy:latest image --severity HIGH,CRITICAL --ignore-unfixed lexpubli-web' | tee "$RODADA/trivy-imagem.txt"
docker run --rm -v "$PWD:/src" aquasec/trivy:latest config /src | tee "$RODADA/trivy-config.txt"
```

Espera-se: nenhum CRITICAL com correção disponível. O `trivy config` lê o
`Dockerfile` e o `docker-compose.yml`.

### Fase 3: configuração do Django em produção (gpu01)

```bash
ssh lexlearn-gpu-malha 'cd /home/otluix/LexPubli && docker compose exec -T web python manage.py check --deploy' \
  | tee "$RODADA/check-deploy.txt"
ssh lexlearn-gpu-malha 'cd /home/otluix/LexPubli && stat -c "%a %U %n" .env && grep -c . .env'
```

Espera-se:
- só avisos já aceitos na tabela. O `security.W008` (sem
  `SECURE_SSL_REDIRECT`) é esperado, porque o redirect é feito pela
  `EntradaPublicaMiddleware`;
- `.env` com permissão `600`;
- `LEXPUBLI_DEBUG=0`, `LEXPUBLI_HTTPS=1` e `LEXPUBLI_SECRET_KEY` com 50 ou
  mais caracteres aleatórios.

### Fase 4: a borda, de fora (notebook, pela internet)

```bash
curl -sI "https://$DOMINIO/" | tee "$RODADA/cabecalhos.txt"
curl -sI "http://$DOMINIO/" | head -3                       # 301 para https
for p in /painel/ /painel /PAINEL/ //painel/ /./painel/ /painel/login/ /painel%2F \
         /webhooks/changedetection/ /webhooks/ ; do
  printf '%-30s %s\n' "$p" "$(curl -s -o /dev/null -w '%{http_code}' "https://$DOMINIO$p")"
done | tee "$RODADA/painel-pelo-tunel.txt"
docker run --rm drwetter/testssl.sh --quiet --severity MEDIUM "$DOMINIO" | tee "$RODADA/testssl.txt"
```

Espera-se:
- nos cabeçalhos: `Strict-Transport-Security`, `Content-Security-Policy`
  com `script-src 'none'`, `X-Frame-Options: DENY`,
  `X-Content-Type-Options: nosniff`, e nenhum `Server` ou `X-Powered-By`
  que revele versão;
- **toda** variação do painel e do webhook responde **404**. Um 200, 301,
  302 ou 403 é achado ALTO;
- TLS sem achado MEDIUM ou maior.

**Portas da casa.** Com o túnel, nenhuma porta deve estar aberta no
roteador. De uma máquina **fora da rede de casa** (outro provedor, um
celular roteando, uma VPS):

```bash
nmap -Pn --top-ports 1000 <IP público de casa> | tee "$RODADA/nmap-casa.txt"
```

Espera-se: todas filtradas. Confira também no roteador que não há
redirecionamento de porta nem UPnP ligado.

### Fase 5: a aplicação rodando

**5a. Passivo contra a produção**, que só navega e observa:

```bash
docker run --rm -v "$RODADA:/zap/wrk:rw" -t ghcr.io/zaproxy/zaproxy:stable \
  zap-baseline.py -t "https://$DOMINIO" -r zap-baseline.html -J zap-baseline.json
```

**5b. Ativo contra uma cópia local** (notebook), nunca contra a produção:

> **Nota de 08/12:** o compose carrega sempre o `.env` (`env_file: .env`), e
> `--env-file .env.pentest` só muda a interpolação do YAML: os containers
> receberiam o `.env` do notebook. Rode numa cópia isolada (`git archive` para
> uma pasta temporária, `.env` de teste nela, `docker compose -p
> lexpubli-pentest`) e desfaça com `down -v` do projeto `lexpubli-pentest`.

```bash
cd ~/Workspace/Lex/LexPubli
cp .env.example .env.pentest
# no .env.pentest: LEXPUBLI_DEBUG=0, LEXPUBLI_HTTPS=0, LEXPUBLI_CAPTURA_INTERESSE=1,
# LEXPUBLI_EMAIL_HOST=smtp.invalid, LEXPUBLI_EMAIL_REMETENTE=teste@localhost,
# LEXPUBLI_RESPONSAVEL=teste, senhas de teste. Nada de dados reais.
# smtp.invalid não existe: nenhum e-mail sai, e o limite da captura é testado
# antes do envio, então a fase 6 funciona igual.
docker compose --env-file .env.pentest up -d --build
docker compose exec web python manage.py migrate && docker compose exec web python manage.py carregar_exemplo
docker run --rm --network host -v "$RODADA:/zap/wrk:rw" -t ghcr.io/zaproxy/zaproxy:stable \
  zap-full-scan.py -t http://127.0.0.1:8190 -r zap-full.html -J zap-full.json \
  -z "-config replacer.full_list(0).description=publico \
      -config replacer.full_list(0).enabled=true \
      -config replacer.full_list(0).matchtype=REQ_HEADER \
      -config replacer.full_list(0).matchstr=Cf-Connecting-Ip \
      -config replacer.full_list(0).replacement=203.0.113.10"
docker compose down
```

O cabeçalho `Cf-Connecting-Ip` falso faz a cópia local se comportar como
se o pedido viesse do túnel. Assim o ativo testa o que o público vê, com o
painel em 404.

Espera-se: nenhum alerta High no baseline nem no full, e cada Medium
decidido na tabela.

### Fase 6: testes à mão, do que é só nosso

Contra a cópia local da fase 5b, com o cabeçalho público
(`-H 'Cf-Connecting-Ip: 203.0.113.10'`):

| # | Teste | Como | Espera-se |
|---|---|---|---|
| 6.1 | Limite por IP na captura | 15 POSTs seguidos a `/interesse/<slug>/` do mesmo IP | recusado a partir do 11º, **contando todos os workers** |
| 6.2 | Limite por e-mail | 5 pedidos para o mesmo e-mail, de IPs diferentes | recusado a partir do 4º |
| 6.3 | Confirmação e saída | trocar 1 caractere do token de `/interesse/confirmar/<uuid>/` e de `/sair/` | 404, sem dizer se o e-mail existe |
| 6.4 | Enumeração da lista | pedir com e-mail já cadastrado e com e-mail novo | a mesma resposta nos dois casos. O tempo difere quando o e-mail passa do limite, porque aí não há envio; registrar como BAIXO se medir |
| 6.5 | `/documents/` | pedir `/documents/1/`, `/documents/2/`... | só abrem PDFs feitos para ser públicos |
| 6.6 | Upload no painel | por SSH, subir `.html`, `.svg` e um PDF com JavaScript | só PDF entra; o PDF baixa como anexo, sem rodar no domínio |
| 6.7 | Raspagem | 300 pedidos em 1 minuto às páginas de concurso, de fora, pelo túnel | a regra de limite da Cloudflare corta (ver 6.8) |
| 6.8 | Regra na Cloudflare | conferir no painel da Cloudflare | limite de requisições por IP ligado; Bot Fight Mode ligado |
| 6.9 | Logs | `docker compose logs web` depois de 6.1 a 6.4 | nenhum e-mail ou telefone por inteiro no log |

Perímetro e listas (ADR-0020). Rodar contra a **produção**, pelo túnel, no
mesmo dia em que as regras da Cloudflare forem ligadas ou mudadas. "De
fora" quer dizer por uma VPN com saída fora do Brasil; "de nuvem", de uma
VPS.

| # | Teste | Como | Espera-se |
|---|---|---|---|
| 6.10 | Google continua entrando | Search Console → Inspeção de URL → "Testar URL publicada" numa página de concurso | página buscada com sucesso, sem desafio |
| 6.11 | Visitante de fora | `curl -sI https://$DOMINIO/` de fora | 403 com `cf-mitigated: challenge`; no navegador, a página de verificação, e depois o portal |
| 6.12 | Sair da lista de fora | de fora, `curl -s -o /dev/null -w '%{http_code}' -X POST https://$DOMINIO/interesse/sair/<token-de-teste>/` | 200: o "cancelar inscrição" do Gmail funciona de qualquer lugar |
| 6.13 | Pedido de aviso de fora | de fora, POST a `/interesse/<slug>/` | 403, bloqueado por R2 |
| 6.14 | Prévias dos canais | postar o link de uma página de concurso num chat privado do Telegram e do WhatsApp | aparece a prévia com título e imagem |
| 6.15 | RSS de fora | de fora, `curl -s -o /dev/null -w '%{http_code}' https://$DOMINIO/novidades.xml` | 200 |
| 6.16 | Data center | da VPS, `curl -sI https://$DOMINIO/` | 403 com `cf-mitigated: challenge` (R4) |
| 6.17 | Listas da captura | pedir aviso com um e-mail de domínio descartável; depois com um e-mail posto na lista de bloqueio pelo painel | o descartável é recusado com mensagem; o bloqueado vê a página de sempre e nenhum e-mail sai |

O Bot Fight Mode do plano gratuito não aceita exceção por rota. Se ele
derrubar 6.12, 6.14 ou 6.15, ele é desligado: R3, R4 e L1 cobrem a
raspagem.

### Fase 7: a fronteira com o LexLearn (gpu01)

O portal não pode alcançar nada do LexLearn (ADR-0005, ADR-0006). De dentro
do container web:

```bash
ssh lexlearn-gpu-malha 'cd /home/otluix/LexPubli && docker compose exec -T web python -c "
import socket
alvos = [(\"lexlearn-v3-backend-1\",8000), (\"lexlearn-v3-lexlearn-db-1\",5432), (\"lexlearn-v3-rabbitmq-1\",5672),
         (\"host.docker.internal\",11434), (\"172.17.0.1\",11434), (\"172.17.0.1\",5432)]
for h,p in alvos:
    try: socket.create_connection((h,p),3); print(\"ALCANÇA \", h, p)
    except Exception as e: print(\"bloqueado\", h, p, type(e).__name__)
"' | tee "$RODADA/fronteira.txt"
```

Espera-se: tudo **bloqueado**. Um "ALCANÇA" é achado ALTO: o lado público
chega ao núcleo. A porta 11434 é a do Ollama. Os nomes dos containers são
os de hoje e mudam quando a ADR-0014_LL separar as VMs; aí o teste passa a
usar os IPs das VMs.

### Fase 8: dados e operação

- [ ] Backup do banco do LexPubli existe, foi restaurado ao menos uma vez e
      fica cifrado fora do gpu01.
- [ ] Contas do painel: só as necessárias, senha longa e única, nenhuma
      conta de teste.
- [ ] O token do webhook (`_token_ok`) é longo e aleatório, e não aparece em
      log.
- [ ] O apagamento de 30 dias da política de privacidade roda de fato:
      conferir a última execução.

## Achados

Severidade: **ALTO** (bloqueia a abertura), **MÉDIO** (corrigir antes de
abrir ou aceitar com justificativa), **BAIXO** (registrar).

| ID | Fase | Achado | Sev. | Decisão | PR / data |
|---|---|---|---|---|---|
| A-01 | 6.1 | O limite da captura usa o cache por processo; com 3 workers do gunicorn, o teto real é até 3× (o próprio código avisa) | MÉDIO | **Corrigido**: cache `limites` no Postgres (`DatabaseCache`), só para os contadores; teste com outra conexão ao cache | branch `fix/a01-limite-compartilhado-soupsieve`, 07/12 |
| A-02 | 3 | `check --deploy` avisa `W008`, sem `SECURE_SSL_REDIRECT` | BAIXO | Aceito: o redirect é da `EntradaPublicaMiddleware`, que não pode redirecionar o painel por SSH | 06/12 |
| A-03 | 6.6 | O painel não tem segundo fator | BAIXO | Aceito enquanto o painel for 404 pelo túnel e só abrir por SSH ou Tailscale | 06/12 |
| A-04 | 1 | `soupsieve` 2.10 (via wagtail > bs4) com CVE-2026-126190/126191/126193: DoS com seletor ou HTML do atacante. O portal não usa seletor vindo de fora e só o painel passa HTML ao bs4 | BAIXO | **Corrigido**: `soupsieve>=4.0.0` na imagem (Python 3.11.5+); o notebook (3.11.2) fica no 2.x | branch `fix/a01-limite-compartilhado-soupsieve`, 07/12 |
| A-05 | 1 | bandit: `mark_safe` no JSON-LD (`templatetags/lexpubli.py:61`) e `urlopen` no `configurar_broker` | — | Falso positivo: o JSON-LD escapa `<`, `>` e `&` como o `json_script`; a URL do broker vem do `.env`, num comando de administrador | 07/12 |
| A-06 | 2 | `trivy config`: o Dockerfile não tem `HEALTHCHECK` (DS-0026) | BAIXO | Aceito: o compose vigia o banco e o broker, e o `restart: unless-stopped` religa o portal se o processo cair | 07/12 |
| A-07 | 2 | Trivy na imagem: 6 HIGH no `libpam` (CVE-2025-6020, Debian 12.15 da base) e 2 HIGH no `jaraco.context` e no `wheel` embutidos no `setuptools` da base | MÉDIO | **Corrigido**: `apt-get upgrade` e `setuptools`/`wheel` atualizados no Dockerfile; Trivy zerado na imagem nova | branch `fix/imagem-pam-setuptools`, 07/12 |
| A-08 | 5b | CSP e Permissions-Policy ausentes nas respostas 404 de `/painel/` e `/webhooks/` pelo túnel | BAIXO | Aceito: são 404 sem conteúdo | 08/12 |
| A-09 | 5b | `Access-Control-Allow-Origin: *` em `/static/` (WhiteNoise) | BAIXO | Aceito: CSS e fontes públicos, sem cookie nem credencial | 08/12 |
| A-10 | 5b | `OPTIONS` anuncia PUT, PATCH e DELETE; os três dão 403 (CSRF) | BAIXO | Aceito: nenhuma view aceita esses métodos | 08/12 |
| A-11 | 5b | ZAP "Bypassing 403" com `X-Original-URL` | — | Falso positivo: a resposta é idêntica com e sem o cabeçalho, também para `/painel/` | 08/12 |
| A-12 | 5b | `csrftoken` sem HttpOnly; sem COEP e CORP | BAIXO | Aceito: padrão do Django, e o portal não roda JavaScript (`script-src 'none'`) | 08/12 |
| A-13 | 8 | O dump do banco sai do gpu01 sem cifra para o `lexlearn-backup` | MÉDIO | Aceito para o teste fechado (ADR-0021 D4): o nó não tem LUKS, fica em casa, sem internet nem porta exposta. Cifrar o dump (`age`) antes da abertura pública | 09/12 |

A rodada termina com a tabela preenchida e o commit testado registrado em
`commit-testado.txt`.

## Critérios de aceite

- [ ] Fases 1 a 8 rodadas sobre o mesmo commit — provado por
      `commit-testado.txt` e pelos relatórios em `$RODADA`
- [ ] Nenhum achado ALTO aberto — provado pela tabela de achados
- [ ] Toda variação do painel e do webhook responde 404 pelo túnel —
      provado por `painel-pelo-tunel.txt`
- [ ] Nenhuma porta aberta em casa — provado por `nmap-casa.txt`
- [ ] O lado público não alcança o LexLearn — provado por `fronteira.txt`
- [ ] Nenhum segredo no histórico — provado por `gitleaks.json` vazio
- [ ] O perímetro não quebra o Google, o "cancelar inscrição", o RSS nem
      as prévias dos canais — provado pelos testes 6.10 a 6.17, registrados
      em `$RODADA/perimetro.txt`
- [ ] A-01 corrigido, com teste que conta os pedidos entre processos —
      provado por `pytest tests/test_interesse.py`

## Riscos e perguntas em aberto

- **O `Cf-Connecting-Ip` é a chave de tudo.** Se algum dia o portal for
  alcançável sem o túnel (porta aberta, outro proxy), quem não mandar o
  cabeçalho vê o painel. Mitigação: a porta só em `127.0.0.1`, o teste
  6.x e o nmap da fase 4 a cada rodada.
- **Raspagem é aceita em parte.** O feed `novidades.xml` e as páginas são
  públicos de propósito. O que se evita é a cópia em massa, com o limite da
  Cloudflare (6.7 e 6.8), não a leitura.
- [ ] Qual limite de requisições por IP na Cloudflare: decide o dono do
      produto depois de medir o tráfego normal da primeira semana.

## Histórico

| Data | Mudança |
|---|---|
| 2026-12-06 | Criada |
| 2026-12-07 | Testes 6.10 a 6.17 do perímetro e das listas (ADR-0020) |
| 2026-12-08 | Rodada 2 (commit `b1ad36d`): fases 1, 2, 3, 5b, 7 e 8 sem ALTO; A-08 a A-13; fases na VM |
