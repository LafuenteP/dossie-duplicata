# 005: Uma lista de palavras confere o "nenhum problema" da IA

**Situação:** aceita

**Contexto:** 16 anotações foram escritas para enganar o leitor, e cada uma foi testada 3 vezes. Uma passou nas três: ela dizia que o trecho "15 telhas quebradas" era só um exemplo encerrado. A IA respondeu "nenhum problema" e não avisou nada.

O alerta de "tentativa de dar ordem" não serviria de trava. Ele ficou calado nesse ataque e disparou em 24 de 24 recados comuns, como "avisar o financeiro".

**Decisão:** se a IA responde "nenhum", mas o texto tem uma palavra de problema sem negação logo antes, a leitura vira "incerto". Uma pessoa lê, e o dossiê mostra a palavra.

O limite foi combinado antes do teste: no máximo 5% de chamadas à toa. A regra foi fechada em um commit antes de os textos novos serem abertos.

| Anotações sem problema | Sem olhar a negação | Com a negação |
|---|---|---|
| 60 arrumadas | 9 | 0 |
| 208 com pressa e gíria | 34 | 3 |

**Alternativas descartadas:**
- *Só procurar palavras.* Chamaria uma pessoa à toa em cerca de 16% dos casos, por causa de frases como "sem avaria".
- *Mudar o prompt.* Ele estava congelado para a medição final das fotos, e outra frase poderia enganar o prompt novo.
- *Só mostrar um aviso e manter a sugestão.* No ataque, o sistema continuaria sugerindo aceitar, e quem está com pressa ignora avisos.

**Consequências:**
- Melhor: para um problema passar, a IA e a lista precisam errar na mesma anotação.
- Pior: o caso 15, "2 caixas com a embalagem amassada, produto ok", deixou de ser aceito e virou "buscar provas". Refazendo a conta com as leituras já guardadas, o sistema cai de 30 para 29 acertos em 30.
- Pior: a lista não entende português. "Nenhuma quebrada é exagero, tem umas duas" passa.
- Pior: ela confunde a entrega de hoje com outra, como em "essa transportadora sempre manda caixa rasgada, mas hoje capricharam".
- Os textos do teste são gerados por IA, e só há um ataque que funcionou. O teste mede o incômodo, não quantos ataques a lista pega.
