"""Gera os HTML da página de perfil para quem quiser ver o resultado.

perfil_consulta.html vem de uma consulta real com JOIN e agregação.
perfil_dois_ramos.html vem de um JSON escrito neste script, com dois filhos
na raiz, para ver a cor e o rótulo do operador mais lento.
Os HTML ficam na pasta local e não entram no repositório.
Rode no Python em que o pacote com ProfilingInfo alterado está instalado.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import duckdb
from duckdb.query_graph import ProfilingInfo

ROOT = Path(__file__).resolve().parent


def perfil_real() -> None:
    profile_path = ROOT / "perfil_consulta.json"
    html_path = ROOT / "perfil_consulta.html"
    con = duckdb.connect()
    con.execute("PRAGMA enable_profiling='json'")
    con.execute("PRAGMA profiling_mode='detailed'")
    log = Path(tempfile.gettempdir()) / "duckdb_perfil_log.json"
    con.execute(f"PRAGMA profiling_output='{log}'")
    con.execute("CREATE TABLE a AS SELECT i AS id, i % 3 AS k, i * 1.25 AS valor FROM range(5000) t(i)")
    con.execute("CREATE TABLE b AS SELECT i AS id, i % 3 AS k FROM range(4000) t(i)")
    con.execute(
        """
        SELECT a.k, count(*) AS n, sum(a.valor) AS total
        FROM a
        JOIN b ON a.k = b.k
        WHERE a.valor > 10
        GROUP BY a.k
        ORDER BY total DESC
        """
    )
    profile_path.write_text(con.get_profiling_information(), encoding="utf-8")
    ProfilingInfo(con).to_html(output_file=str(html_path))


def perfil_dois_ramos() -> None:
    profile_path = ROOT / "perfil_dois_ramos.json"
    html_path = ROOT / "perfil_dois_ramos.html"
    synthetic = {
        "cpu_time": 0,
        "latency": 1.0,
        "total_bytes_read": 0,
        "total_bytes_written": 0,
        "system_peak_buffer_memory": 0,
        "cumulative_rows_scanned": 2,
        "query_name": "perfil sintetico com dois filhos na raiz",
        "children": [
            {
                "operator_type": "RAMO_A",
                "operator_timing": 0.2,
                "operator_cardinality": 1,
                "result_set_size": 1,
                "extra_info": {},
                "children": [],
            },
            {
                "operator_type": "RAMO_B",
                "operator_timing": 0.8,
                "operator_cardinality": 1,
                "result_set_size": 1,
                "extra_info": {},
                "children": [],
            },
        ],
    }
    profile_path.write_text(json.dumps(synthetic), encoding="utf-8")
    ProfilingInfo(from_file=str(profile_path)).to_html(output_file=str(html_path))


if __name__ == "__main__":
    perfil_real()
    perfil_dois_ramos()
    print("HTML gerados em", ROOT)
