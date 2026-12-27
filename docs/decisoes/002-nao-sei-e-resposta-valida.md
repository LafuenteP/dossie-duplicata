# 002: Dizer "não sei" é uma resposta válida

**Situação:** aceita

**Contexto:** diante de uma anotação que nem o autor entenderia, o LLM respondeu "nenhum problema". Dizer que não houve problema quando não deu para entender é como escrever 0 onde deveria ser vazio.

**Decisão:** o sistema pode não concluir, em três situações:
- a anotação é `incerto`: pede confirmação a quem recebeu;
- falta prova ou documento: sugere buscar provas;
- há problema, mas o prazo de recusa venceu: encaminha sem sugerir.

**Alternativas descartadas:**
- *Obrigar o LLM a escolher um problema.* Foi a primeira versão, e ele chutava.
- *Pedir ao LLM uma confiança de 0 a 100.* O número que ele escreve sobre si mesmo não é uma probabilidade confiável.

**Consequências:**
- Melhor: na medição final, nenhuma anotação confusa virou "nenhum problema".
- Pior: ter a opção não garante o uso. Só 1 das 3 confusas foi marcada como `incerto`; as outras duas foram lidas como falta.
- Quanto mais o sistema passa adiante, menos ele erra e menos ele resolve. Por isso a avaliação também conta as dúvidas desnecessárias.
