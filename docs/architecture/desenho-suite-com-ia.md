<!-- Arquivo:  docs/architecture/desenho-suite-com-ia.md
     Função:   desenho de referência de como a suíte Lex usa IA: as cinco
               funções do negócio, a equipe de agentes, cada um no seu
               perímetro, e a aprovação humana antes de tudo que sai. Mostra
               as ADRs que cada parte tem de respeitar. Não decide nada novo;
               o que ainda falta decidir está no fim. -->

# Desenho: a suíte Lex com IA

- Data: 2026-12-02
- Quadro original (editável, com as cores):
  https://claude.ai/artifact/7Y8iUqMK7EdhAT88UQu9As
- Fluxos em BPMN (verticalização e itinerário):
  https://claude.ai/artifact/VXz1AraFXsff2JurZfiGoz
- Imagem do quadro, para ler sem acesso ao Claude:
  [desenho-suite-com-ia.png](desenho-suite-com-ia.png)

**Cada agente no seu perímetro; nada sai sem você.**

O desenho parte de um modelo comum de "empresa com IA" (funções do negócio →
ferramentas → equipe de agentes → uma pessoa que aprova) e o adapta às
fronteiras da suíte. A diferença principal: no modelo comum, uma "ponte"
(MCP) liga todas as ferramentas a um agente só. Aqui isso é **proibido**,
porque esse agente seria o canal LexLearn → LexPubli que a decisão de 02/11
recusou (ADR-0005, ADR-0012_LL). A ponte da suíte é o LexCorpus, e ela só
transporta.

## O desenho

```mermaid
flowchart LR
  subgraph NEG["O negócio"]
    V["1 VENDER · lista de espera<br/>SPEC-0002 D9 · D11"]
    A["2 ATENDER · canais<br/>SPEC-0002 D12"]
    C["3 COBRAR · não existe ainda<br/>ADR-0007_LL"]
    O["4 ORGANIZAR · GitHub, backlogs, ADRs<br/>ARQUITETURA-DA-SUITE §9"]
    D["5 DIVULGAR · radar, vitrine, boletim<br/>ADR-0008 · ADR-0015 · SPEC-0004"]
  end
  subgraph IA["A estrutura de IA"]
    subgraph L3["3 · Quem cuida do todo: VOCÊ"]
      VC["Curador no LexPubli · Administrador no LexLearn<br/>Publicar · Enviar · Importar pacote<br/>ADR-0002 · ADR-0012_LL · ADR-0015_LL · ADR-0016 D5"]
    end
    subgraph L2["2 · A equipe: um agente por função, no seu lado"]
      AG1["Divulgar · LexPubli · agora"]
      AG2["Atender · LexPubli · depois"]
      AG3["Coleta · LexCorpus · existe"]
      AG4["Questões · LexLearn · existe"]
      AG5["Itinerário · LexLearn · depois"]
    end
    subgraph L1["1 · As ferramentas"]
      F1["LexPubli: canais, e-mail e CRM, radar"]
      F2["/data/raw/editais"]
      F3["LexLearn: Ollama no gpu01, Postgres e fila"]
      HUB(("LexCorpus<br/>a ponte: transporta, não processa"))
      X["PROIBIDO: um MCP com acesso aos dois lados"]
    end
  end
  V --- L3
  A --- L2
  C -.- L3
  O --- L3
  D --- L2
  F1 -- eventos --> HUB
  F3 -. resumo, em estudo .-> HUB
  L2 -- rascunhos --> L3
```

## O que cada parte respeita

| Parte | Regra | Onde está |
|---|---|---|
| Você aprova | Nada é publicado, enviado ou importado sem o curador ou o Administrador | ADR-0002, ADR-0012_LL, ADR-0015_LL, ADR-0016 D5 |
| Agentes | Cada agente roda e lê só do seu lado; nenhum atravessa a fronteira | ADR-0005, ADR-0012_LL |
| GPU | Um modelo por vez no gpu01; o Ollama não atende agente do lado público | ADR-0004_LL, ADR-0008_LL, ADR-0014_LL |
| Divulgar | Só dado público nos prompts; dados de lead nunca | SPEC-0002 D9, LGPD |
| Atender | Automático só com a API oficial do WhatsApp; nunca dúvida jurídica sozinho; não lê o LexLearn | SPEC-0002 (ordem, passo 3), ADR-0018 |
| Vender | Só o que o lead consentiu; sem produto, "quero saber quando abrir" | SPEC-0002 D9, D11 |
| Cobrar | Não existe até o LexLearn ter cadastro, pagamento e autenticação | ADR-0007_LL |
| Itinerário | Parser sem LLM; embeddings só propõem; "casado" só com 99% | ADR-0013_LL + Adendo A, ADR-0016 |
| Portal público | Perímetro Brasil, desafio e listas de bloqueio na borda da Cloudflare, nunca no Django; pedido de aviso só do Brasil | ADR-0020 (proposto) |
| Ponte | O LexCorpus transporta, não processa; o canal do LexLearn ainda está em estudo | ADR-0002, ADR-0010, ADR-0016 D4 |

## O que ainda não está decidido

- **Onde roda o agente Divulgar** e **a regra "cada agente no seu
  perímetro"**: propostas na ADR-0019 (VM de canais, com o n8n, e VM de modelo,
  na rede do LexPubli; modelo local em CPU, API externa só como exceção medida para o Atender).
- **Como o Atender funciona no WhatsApp**: proposta na ADR-0018.
- **O perímetro do portal e as listas de bloqueio**: proposta na ADR-0020.
