# Mapa do processo: da compra à decisão sobre a duplicata

**Objetivo:** reunir pedido, nota e relato do recebimento, encontrar o que não bate e recomendar aceitar, recusar ou buscar provas antes do prazo. Se há problema e o prazo de recusa já venceu, o sistema não recomenda nada e encaminha o caso. A decisão final é de uma pessoa.

## Caso de exemplo (fictício)
- Pedido e nota: 100 caixas a R$ 50, total de R$ 5.000.
- Recebimento: 92 caixas e a anotação "8 caixas molhadas, motorista não quis esperar".
- Faltam 4 dias para o prazo de recusa.

## Caminho
```mermaid
flowchart TD
  A[1. Pedido] --> B[2. Nota e duplicata]
  B --> C[3. Recebimento]
  C --> D[4. Python compara]
  D --> E{Tudo bate e não há anotação?}
  E -->|sim| H[Dossiê: aceitar]
  E -->|não| F[5. LLM lê a anotação]
  F -->|números batem e relato sem problema| H
  F --> R{Avaria provada e risco nosso?}
  R -->|sim| H
  R -->|não| S{Avaria ou falta em até 1%?}
  S -->|sim, com cuidado| H
  S -->|não| P{Prazo de recusa venceu?}
  P -->|sim| M[Dossiê: encaminhar]
  P -->|não| G{6. Há motivo e provas?}
  G -->|sim| I[Dossiê: recusar]
  G -->|não| J[Dossiê: buscar provas]
  H --> K[7. Financeiro decide]
  I --> K
  J --> L[Áreas enviam as provas]
  L --> P
  M --> K
  J -->|prazo perto do fim| K
```

## Etapas
| Etapa | Quem faz | Entrada | Saída | O que pode dar errado | Quem resolve |
|---|---|---|---|---|---|
| 1. Fazer o pedido | Compras | Necessidade de compra | Quantidade, preço, prazo e condição do frete | Condição do frete não registrada | Compras |
| 2. Enviar e cobrar | Fornecedor | Pedido | Caixas, nota e duplicata | Nota diferente do pedido | Compras, com o fornecedor |
| 3. Conferir a entrega | Recebimento | Caixas e nota | 92 caixas e anotação | Ninguém anota o problema na hora | Recebimento, buscando fotos ou testemunha |
| 4. Comparar | Sistema (Python) | Pedido, nota e registro do recebimento | 8 caixas de diferença, R$ 400 em divergência | Falta um dos três documentos | Área dona do documento |
| 5. Ler a anotação | Sistema (LLM) | Texto da anotação | Possível avaria e o trecho "8 caixas molhadas" | O LLM cita um trecho que não existe | Python detecta, pessoa revisa |
| 6. Conferir provas e montar o dossiê | Sistema (Python) | Possível motivo e provas disponíveis | Recomendação, provas que faltam e dias restantes | As provas não chegam a tempo | Financeiro, com urgência |
| 7. Decidir | Financeiro | Dossiê | Decisão, motivo, provas usadas, nome e data | Decidir sem ler as provas ou perder o prazo | Financeiro |

## Provas para avaria
| Pergunta | Prova | A quem pedir |
|---|---|---|
| Quando aconteceu? | Comprovante de entrega, com ressalva se houver | Recebimento ou transportadora |
| O que aconteceu? | Fotos e relatório de conferência | Recebimento |
| De quem era o risco? | Condição do frete no pedido ou contrato | Compras |

## Exceções
1. **Falta prova:** o sistema para, diz o que falta e a quem pedir.
2. **Prazo de recusa perto do fim:** avisa o financeiro com urgência. **Se já venceu e há problema:** a saída é "encaminhar" ao financeiro, que pode acionar o jurídico.
3. **Anotação que não dá para entender:** o sistema não supõe que está tudo certo e pede confirmação ao recebimento.
4. **Anotação e contagem se contradizem:** o LLM lê de novo, até três vezes, e vale a maioria. Se a contradição continua, o problema na entrega não vira recusa, e o sistema pede nova conferência.
5. **Fontes que discordam entre si ou trecho que não existe na anotação:** uma pessoa revisa.

## Perguntas
**Onde o processo fica parado?**
Quando não há provas. O prazo continua correndo enquanto isso.

**O que acontece quando falta informação?**
O sistema não conclui: ele aponta o que falta e passa para uma pessoa.

**Que erro custa mais caro?**
- No processo: não perceber um problema na entrega.
- No sistema: recomendar aceitar com divergência ou recomendar recusar sem prova.

**O que não deve ser automatizado?**
A decisão final. Uma IA não pode ser responsabilizada eticamente por uma decisão que pode causar dano. Além disso, a decisão é difícil de desfazer, e o sistema só vê parte da história.

## Limitações
- Se todas as fontes estiverem erradas do mesmo jeito, o sistema não percebe.
- A lista de provas é uma simplificação do projeto, não orientação jurídica.
- Não foi verificado se é possível aceitar só parte da duplicata.
- Só trata venda de mercadorias, com dados fictícios.
