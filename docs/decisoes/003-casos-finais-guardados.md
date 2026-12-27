# 003: Casos finais guardados até o fim

**Situação:** aceita

**Contexto:** ajustar o prompt olhando para os mesmos casos que medem o resultado faz o número parecer melhor do que é.

**Decisão:** separar os casos em ajuste e final. O prompt só muda com base no ajuste, e a medição final roda uma vez. O programa bloqueia a segunda. Nas anotações, a divisão é por jeito de escrever: quem está na final não aparece no ajuste.

**Alternativas descartadas:**
- *Usar todos os casos para ajustar.* Daria um número maior, que não provaria nada.
- *Corrigir o prompt depois de ver a final.* Os casos deixariam de valer como prova.

**Consequências:**
- Melhor: repetir as rodadas de ajuste mostrou que o prompt 1 dava respostas diferentes para a mesma frase, antes da medição final.
- Pior: os defeitos achados na final, como o alerta falso de ordem, ficam registrados e sem conserto até existir um novo conjunto de teste.
