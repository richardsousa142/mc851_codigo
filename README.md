# MC851-A — alterações no DuckDB 1.5.6

Para testar as implementações, o caminho é baixar este repositório. O código alterado, o `catalogo.xml` e os scripts `gerar_perfil.py` e `exemplo_motor_xml.py` estão aqui. Sem o download, a página do grafo e a leitura de XML não ficam reproduzíveis.

O motor em C++ não foi recompilado. As mudanças ficam no pacote Python instalado por pip. A pasta `pacote/` guarda essa distribuição, incluindo o binário `_duckdb.cpython-314-darwin.so` (macOS, Python 3.14) e a licença MIT em `pacote/LICENSE`. Os trechos novos no código da biblioteca estão marcados com `MC851-A`.

Há duas implementações. A primeira muda a página HTML do perfil da consulta. A segunda lê XML: o documento vira uma árvore, a árvore vira JSON, e o `read_json` do DuckDB monta a relação.

## Arquivos da biblioteca

Alterados em `pacote/duckdb/`:

| Arquivo | O que mudou |
| --- | --- |
| `query_graph/__main__.py` | A classe `ProfilingInfo` monta a página do grafo. Porcentagem, cor do operador mais lento, tempos, escape de HTML e a leitura de `cpu_time`. |
| `udf.py` | A função `rotulo`, usada no teste inicial. Prefixa o texto com `[MC851-A]`. |
| `__init__.py` | Exporta `rotulo` e registra `create_function("rotulo", rotulo)`. Exporta `read_xml`. |

Acrescentados:

| Arquivo | O que faz |
| --- | --- |
| `motor_xml.py` | O motor. XML vira árvore e a árvore vira JSON. |
| `read_xml.py` | Chama o motor, grava o JSON e abre esse arquivo com `read_json`. |

## Página do grafo

`ProfilingInfo` lê o JSON do perfil e gera o HTML. A página passou a mostrar:

- Porcentagem com duas casas (`53.90%`). O original cortava o texto com `str(porcentagem * 100)[:6]`.
- O operador de maior `operator_timing` com fundo `#009982`, texto branco e o rótulo **mais lento**. Os outros vão de `(244, 251, 249)` até `(0, 153, 130)`, na proporção desse máximo. A escala original ia de `#f7fff0` a `#c8ff96`. O topo traz a frase "Operador mais lento em destaque."
- Tempo e parcela em todo nó, inclusive quando `result_set_size` é 0.
- SQL e `extra_info` escapados com `html.escape`.
- A parcela do tempo se chama **do CPU** quando `cpu_time` é maior que zero, e usa esse valor como base. Quando a chave não vem no JSON, ou o valor é 0, a parcela se chama **da soma** e a base passa a ser a soma dos `operator_timing`. A [issue 14487](https://github.com/duckdb/duckdb/issues/14487) mostra a página do grafo quebrando porque o código lia uma chave que o JSON do perfil não tinha. O relato abre com `KeyError: operator_timing`. No mesmo texto, o autor aponta que um perfil com métricas customizadas pode omitir campos, e o `query_graph` não trata essa ausência. No DuckDB 1.5.6, a leitura que ainda faz isso com o tempo de CPU é `json_graph["cpu_time"]`. Com `CPU_TIME` desligado em `PRAGMA custom_profiling_settings`, a chave some e a página levanta `KeyError`. O código novo usa `.get("cpu_time") or 0`. Se o total dos tempos é 0, a tabela mostra `0.00%`.

A frase "Operador mais lento em destaque." identifica a página gerada por essa classe. Os tempos mudam a cada consulta.

Para abrir essa página no navegador, no Python em que o pacote alterado está instalado:

```bash
python3 gerar_perfil.py
```

O script grava `perfil_consulta.html`, de uma consulta com `JOIN` e agregação, e `perfil_dois_ramos.html`, de um JSON escrito no próprio script. Esses arquivos ficam na pasta local.

## Motor de XML

O DuckDB não tem um leitor de XML. O que já existe no banco é a leitura de CSV, JSON e Parquet. A implementação não cria um scanner novo no motor em C++. Ela reduz o XML a um JSON, e esse JSON é lido pelo `read_json` que o DuckDB já tem, o workflow foi feito dessa forma para evitar ter que alterar o codigo C++ do DuckDB. A pessoa passa a consultar o arquivo em SQL do mesmo jeito que consultaria um JSON.

A redução começa por uma árvore. Por exemplo o arquivo `catalogo.xml`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<catalogo>
  <livro id="101" categoria="programacao">
    <titulo>Entendendo Estruturas de Dados</titulo>
    <autor>Ana Silva</autor>
    <ano>2025</ano>
    <preco moeda="BRL">79.90</preco>
  </livro>
  <livro id="102" categoria="banco-de-dados">
    <titulo>SQL na Prática</titulo>
    <autor>Carlos Souza</autor>
    <ano>2024</ano>
    <preco moeda="BRL">64.50</preco>
  </livro>
</catalogo>
```

Cada tag desse arquivo vira um nó. O que está dentro da tag vira filho desse nó. `<catalogo>` é a raiz. Os dois `<livro>` são filhos dele. Dentro do primeiro livro, `<titulo>`, `<autor>`, `<ano>` e `<preco>` são filhos do nó `livro`. Atributo e texto ficam no próprio nó: `id` e `categoria` estão no livro, `moeda` está no preço, e `79.90` é o texto desse preço. O título e o autor são nós que só têm texto.

```text
Node("catalogo")
├── Node("livro", attrs={"id": "101", "categoria": "programacao"})
│   ├── Node("titulo", text="Entendendo Estruturas de Dados")
│   ├── Node("autor", text="Ana Silva")
│   ├── Node("ano", text="2025")
│   └── Node("preco", attrs={"moeda": "BRL"}, text="79.90")
└── Node("livro", attrs={"id": "102", "categoria": "banco-de-dados"})
    ├── Node("titulo", text="SQL na Prática")
    ├── Node("autor", text="Carlos Souza")
    ├── Node("ano", text="2024")
    └── Node("preco", attrs={"moeda": "BRL"}, text="64.50")
```

Na passagem para JSON, a árvore vira um objeto com o nome da tag. Os dois filhos `livro` têm o mesmo nome, então viram uma lista dentro de `catalogo`. O texto de `<ano>` é `2025`, um inteiro de até 18 dígitos sem zero à esquerda, e sai como número. O DuckDB lê isso como `BIGINT`. O texto `79.90` é decimal e fica entre aspas, no campo `valor`, para não passar por `DOUBLE`. `moeda` é atributo, então o campo se chama `@moeda`. O mesmo vale para `id` e `categoria`. Um nó que só tem texto, como `<titulo>`, vira o valor daquele campo, sem objeto em volta.

O catálogo acima, depois dessa passagem, fica assim:

```json
{
  "catalogo": {
    "livro": [
      {
        "@id": 101,
        "@categoria": "programacao",
        "titulo": "Entendendo Estruturas de Dados",
        "autor": "Ana Silva",
        "ano": 2025,
        "preco": {
          "@moeda": "BRL",
          "valor": "79.90"
        }
      },
      {
        "@id": 102,
        "@categoria": "banco-de-dados",
        "titulo": "SQL na Prática",
        "autor": "Carlos Souza",
        "ano": 2024,
        "preco": {
          "@moeda": "BRL",
          "valor": "64.50"
        }
      }
    ]
  }
}
```

O XML guarda tudo como texto e fora desse catálogo, o motor também prepara o literal que o `read_json` já reconhece. `true` e `false` saem como booleano. Uma data `2025-03-01` e um timestamp `2025-03-01T14:30:00` continuam string, e o DuckDB infere `DATE` e `TIMESTAMP`. Um `CAST` para `DECIMAL` devolve o preço com as casas que estavam no XML.

`duckdb.read_xml("catalogo.xml")` é a porta dessa redução. A função chama o motor, grava o JSON num arquivo temporário e devolve a relação do `read_json` sobre esse arquivo. O `read_json` procura um arquivo. Um texto JSON colocado no lugar do caminho não é lido como conteúdo.

Essa conversão provavelmente não está completa, documentos com estruturas mais soltas, texto misturado com marcação ou esquemas que mudam de um arquivo para outro ainda pedem ajuste. Melhorias poder ser necessárias para adequar o motor a esses casos.

Para ver a árvore, o JSON e a tabela do `catalogo.xml` no terminal:

```bash
python3 exemplo_motor_xml.py
```

O script usa o `motor_xml.py` da raiz, a mesma implementação que está em `pacote/duckdb/motor_xml.py`.
