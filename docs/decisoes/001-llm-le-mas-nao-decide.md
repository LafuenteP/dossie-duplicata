# 001: O LLM lê, mas não decide

**Situação:** aceita

**Contexto:** a anotação do recebimento é texto livre, e só um modelo de linguagem lida bem com isso. Mas ele pode inferir algo errado, e uma sugestão errada pode custar dinheiro ou gerar disputa.

**Decisão:** o LLM só diz que problema a anotação relata e cita o trecho. O Python compara os números e aplica as regras. A decisão final é de uma pessoa.

**Alternativas descartadas:**
- *O LLM dar a recomendação.* Uma leitura errada viraria direto uma decisão errada, e seria difícil explicar o motivo.
- *Usar só regras.* Nos 30 casos, elas deixam passar 4 problemas que só aparecem na anotação.

**Consequências:**
- Melhor: quando o LLM leu uma embalagem amassada como avaria, a falta de provas levou a "buscar provas", e não a uma recusa.
- Pior: se os números batem e o LLM lê "nenhum problema" por engano, as regras não percebem. Resta a pessoa que lê o dossiê.
