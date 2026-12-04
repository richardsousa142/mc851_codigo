"""Lê um XML pelo motor e devolve a relação do read_json."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


def read_xml(
    caminho: str | Path,
    *,
    tags_lista: set[str] | None = None,
    achatado_misto: bool = False,
):
    """Converte o XML em JSON com o motor e abre esse JSON no read_json.

    O read_json trata texto JSON solto como nome de arquivo. O motor grava um
    arquivo temporário e a leitura recebe esse caminho. A relação é preguiçosa:
    o arquivo fica no disco até a consulta rodar.
    """
    from duckdb import read_json
    from duckdb.motor_xml import MotorXML

    motor = MotorXML.do_arquivo(
        caminho,
        tags_lista=tags_lista,
        achatado_misto=achatado_misto,
    )
    descritor, nome = tempfile.mkstemp(prefix="duckdb_read_xml_", suffix=".json")
    os.close(descritor)
    motor.gravar(nome)
    return read_json(nome)
