"""Motor de leitura de XML por uma árvore e pelo read_json do DuckDB.

O XML vira nós. Cada nó vira um valor JSON. O arquivo JSON é lido por
read_json_auto, que infere número, booleano, data ISO e timestamp ISO.

Atributos entram com o prefixo @, para não apagar uma tag filha de mesmo nome.
Inteiro só vira número até 18 dígitos, o que cabe em BIGINT. Decimal fica
texto, para o CAST do DuckDB virar DECIMAL sem passar por float nem por DOUBLE.
Texto antes ou depois de uma tag filha entra na lista de conteúdo misto, ou numa
string só quando achatado_misto está ligado. tags_lista força uma tag a ser
sempre lista, mesmo com um único item.
"""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

# 18 dígitos cabem em BIGINT. Chave de 44 dígitos e outros inteiros maiores ficam texto.
_INTEIRO = re.compile(r"^-?(0|[1-9]\d{0,17})$")
_DATA_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIMESTAMP_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


def nome_local(tag: str) -> str:
    if tag.startswith("{") and "}" in tag:
        return tag.rsplit("}", 1)[-1]
    if ":" in tag:
        return tag.split(":", 1)[-1]
    return tag


def tipar_texto(texto: str) -> Any:
    """Converte o texto do XML no literal JSON que o read_json sabe inferir.

    Zero à esquerda não casa com a regex de inteiro, então CEP e código
    continuam string. Inteiro com mais de 18 dígitos também fica string:
    o Python aceitaria, mas o BIGINT do DuckDB não. Decimal também fica
    string: float e o DOUBLE do read_json arredondam valor monetário.
    """
    if texto == "true":
        return True
    if texto == "false":
        return False
    if _DATA_ISO.match(texto) or _TIMESTAMP_ISO.match(texto):
        return texto
    if _INTEIRO.match(texto):
        return int(texto)
    return texto


def _sql_identificador(nome: str) -> str:
    """Aspas duplas: hífen e ponto deixam de ser operadores na SQL."""
    return '"' + nome.replace('"', '""') + '"'


def _sql_texto(valor: str) -> str:
    return "'" + valor.replace("'", "''") + "'"


def _chave_atributo(chave: str) -> str:
    return f"@{chave}"


class No:
    """Uma tag do XML. Atributos e texto ficam no nó. Tags internas são filhos."""

    def __init__(
        self,
        tag: str,
        attrs: dict[str, str] | None = None,
        texto: str | None = None,
        filhos: list[No] | None = None,
        tail: str | None = None,
        tags_lista: set[str] | None = None,
        achatado_misto: bool = False,
    ) -> None:
        self.tag = tag
        self.attrs = dict(attrs or {})
        self.texto = texto
        self.tail = tail
        self.filhos = list(filhos or [])
        self.tags_lista = set(tags_lista or [])
        self.achatado_misto = achatado_misto

    def _campos_atributos(self) -> dict[str, Any]:
        return {_chave_atributo(chave): tipar_texto(valor) for chave, valor in self.attrs.items()}

    def _tem_texto_misto(self) -> bool:
        if not self.filhos:
            return False
        return bool((self.texto or "").strip()) or any((filho.tail or "").strip() for filho in self.filhos)

    def _texto_corrido(self) -> str:
        """Texto do nó, dos filhos e dos tails, na ordem do documento."""
        partes = [self.texto or ""]
        for filho in self.filhos:
            partes.append(filho._texto_corrido())
            partes.append(filho.tail or "")
        return re.sub(r"\s+", " ", "".join(partes)).strip()

    def _valor_misto(self) -> Any:
        """Preserva a ordem: texto da tag, cada filho e o tail desse filho.

        achatado_misto junta isso numa string só. A lista heterogênea vira
        JSON[] ou UNION no read_json e pede union_extract para cada item.
        """
        if self.achatado_misto:
            texto = self._texto_corrido()
            campos = self._campos_atributos()
            if not campos:
                return texto
            campos["conteudo"] = texto
            return campos
        partes: list[Any] = []
        texto = (self.texto or "").strip()
        if texto:
            partes.append(tipar_texto(texto))
        for filho in self.filhos:
            partes.append(filho.para_json())
            cauda = (filho.tail or "").strip()
            if cauda:
                partes.append(tipar_texto(cauda))
        campos = self._campos_atributos()
        if not campos:
            return partes
        campos["conteudo"] = partes
        return campos

    def valor(self) -> Any:
        """Conteúdo do nó, sem o nome da tag. O pai usa a tag como chave."""
        if self._tem_texto_misto():
            return self._valor_misto()
        campos = self._campos_atributos()
        grupos: dict[str, list[Any]] = {}
        ordem: list[str] = []
        for filho in self.filhos:
            if filho.tag not in grupos:
                ordem.append(filho.tag)
                grupos[filho.tag] = []
            grupos[filho.tag].append(filho.valor())
        for tag in ordem:
            valores = grupos[tag]
            if tag in self.tags_lista or len(valores) != 1:
                campos[tag] = valores
            else:
                campos[tag] = valores[0]

        texto = (self.texto or "").strip()
        if texto:
            tipado = tipar_texto(texto)
            if not campos:
                return tipado
            campos["valor"] = tipado
        if not campos:
            return None
        return campos

    def para_json(self) -> dict[str, Any]:
        return {self.tag: self.valor()}

    def desenhar(self, prefixo: str | None = None, ultimo: bool = True) -> str:
        """Desenho da árvore, no formato do estudo."""
        attrs = ""
        if self.attrs:
            dentro = ", ".join(f'"{chave}": "{valor}"' for chave, valor in self.attrs.items())
            attrs = f", attrs={{{dentro}}}"
        texto = f', text="{self.texto.strip()}"' if self.texto and self.texto.strip() else ""
        cauda = f', tail="{self.tail.strip()}"' if self.tail and self.tail.strip() else ""
        linha = f'Node("{self.tag}"{attrs}{texto}{cauda})'
        if prefixo is None:
            linhas = [linha]
            galho = ""
        else:
            conector = "└── " if ultimo else "├── "
            linhas = [prefixo + conector + linha]
            galho = prefixo + ("    " if ultimo else "│   ")
        for indice, filho in enumerate(self.filhos):
            linhas.append(filho.desenhar(galho, indice == len(self.filhos) - 1))
        return "\n".join(linhas)


def _no_de_elemento(elemento: ET.Element, tags_lista: set[str], achatado_misto: bool) -> No:
    return No(
        tag=nome_local(elemento.tag),
        attrs={nome_local(chave): valor for chave, valor in elemento.attrib.items()},
        texto=elemento.text,
        tail=elemento.tail,
        filhos=[_no_de_elemento(filho, tags_lista, achatado_misto) for filho in list(elemento)],
        tags_lista=tags_lista,
        achatado_misto=achatado_misto,
    )


class MotorXML:
    """Lê um XML, expõe a árvore e grava o JSON que o DuckDB abre."""

    def __init__(
        self,
        xml_texto: str,
        tags_lista: set[str] | None = None,
        achatado_misto: bool = False,
    ) -> None:
        self.tags_lista = set(tags_lista or [])
        self.achatado_misto = achatado_misto
        self.raiz = _no_de_elemento(ET.fromstring(xml_texto), self.tags_lista, achatado_misto)

    @classmethod
    def do_arquivo(
        cls,
        caminho: str | Path,
        tags_lista: set[str] | None = None,
        achatado_misto: bool = False,
    ) -> MotorXML:
        return cls(
            Path(caminho).read_text(encoding="utf-8"),
            tags_lista=tags_lista,
            achatado_misto=achatado_misto,
        )

    def arvore(self) -> str:
        return self.raiz.desenhar()

    def objeto(self) -> dict[str, Any]:
        return self.raiz.para_json()

    def json(self, indent: int = 2, objeto: dict[str, Any] | None = None) -> str:
        dados = self.objeto() if objeto is None else objeto
        return json.dumps(dados, ensure_ascii=False, indent=indent)

    def gravar(self, caminho: str | Path, objeto: dict[str, Any] | None = None) -> Path:
        destino = Path(caminho)
        destino.write_text(self.json(objeto=objeto) + "\n", encoding="utf-8")
        return destino

    def _fonte(self, destino: Path) -> str:
        return f"read_json_auto({_sql_texto(str(destino))})"

    def tabela(self, caminho_json: str | Path | None = None):
        """Abre o JSON no read_json_auto. Lista única de registros vira uma linha por item."""
        import duckdb

        objeto = self.objeto()
        destino = Path(tempfile.gettempdir()) / "motor_xml.json" if caminho_json is None else Path(caminho_json)
        self.gravar(destino, objeto=objeto)
        fonte = self._fonte(destino)
        relacao = duckdb.sql(f"SELECT * FROM {fonte}")
        colunas = relacao.columns
        if len(colunas) != 1:
            return relacao
        raiz = _sql_identificador(colunas[0])
        valor = objeto[self.raiz.tag]
        if not isinstance(valor, dict) or len(valor) != 1:
            return relacao
        chave, conteudo = next(iter(valor.items()))
        campo = f"{raiz}.{_sql_identificador(chave)}"
        if isinstance(conteudo, list):
            projecao = f"unnest({campo})"
        elif isinstance(conteudo, dict):
            projecao = campo
        else:
            return relacao
        return duckdb.sql(
            f"""
            SELECT u.*
            FROM (
                SELECT {projecao} AS u
                FROM {fonte}
            )
            """
        )
