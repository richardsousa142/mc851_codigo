"""Mostra a árvore, o JSON e a tabela do motor para quem quiser ver o resultado."""

from pathlib import Path

from motor_xml import MotorXML

RAIZ = Path(__file__).resolve().parent


def mostrar(titulo: str, motor: MotorXML, json_path: Path) -> None:
    print(titulo)
    print(motor.arvore())
    print()
    print(motor.json())
    print()
    tabela = motor.tabela(json_path)
    print(tabela.df().to_string(index=False))
    print(list(zip(tabela.columns, tabela.types)))
    print()


def main() -> None:
    mostrar("CATALOGO", MotorXML.do_arquivo(RAIZ / "catalogo.xml"), RAIZ / "catalogo.json")
    eventos = """
    <eventos>
      <evento id="1">
        <nome>Defesa</nome>
        <disponivel>true</disponivel>
        <publicado>2025-03-01</publicado>
        <inicio>2025-03-01T14:30:00</inicio>
      </evento>
    </eventos>
    """
    mostrar("EVENTO", MotorXML(eventos), RAIZ / "evento.json")

    chaves = """
    <doc>
      <cep>01310100</cep>
      <cnpj>12345678000199</cnpj>
      <ate_bigint>123456789012345678</ate_bigint>
      <chave>12345678901234567890123456789012345678901234</chave>
    </doc>
    """
    print("INTEIROS")
    print(MotorXML(chaves).json())
    print()

    colisao = """
    <livro id="101">
      <id>999</id>
    </livro>
    """
    print("COLISAO")
    print(MotorXML(colisao).json())
    print()

    misto = """
    <descricao>Produto <b>muito</b> bom</descricao>
    """
    print("MISTO")
    print(MotorXML(misto).arvore())
    print(MotorXML(misto).json())
    print("MISTO ACHATADO")
    print(MotorXML(misto, achatado_misto=True).json())
    print()

    nota = """
    <nota-fiscal>
      <item id="1">
        <preco>12345678901234.56</preco>
      </item>
    </nota-fiscal>
    """
    mostrar("NOTA", MotorXML(nota), RAIZ / "nota.json")

    um_livro = """
    <catalogo>
      <livro id="101"><titulo>So um</titulo></livro>
    </catalogo>
    """
    print("UM LIVRO")
    print(MotorXML(um_livro).json())
    print("UM LIVRO COM tags_lista")
    print(MotorXML(um_livro, tags_lista={"livro"}).json())
    print()


if __name__ == "__main__":
    main()
