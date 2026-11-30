"""Cabeçalho das receitas: lê as linhas de comentário iniciais, sem executar nada."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

DADOS_VALIDOS = ("ponto", "linha", "regiao", "nenhum")
_PARAM_RE = re.compile(r"^#\s*Parâmetro:\s*(\w+)\s*=\s*([^(]+?)\s*(?:\((.*)\))?\s*$")
_KEY_RE = re.compile(r"^#\s*(Receita|Descrição|Dados|Parâmetro)\s*:\s*(.*?)\s*$")


@dataclass
class Param:
    nome: str
    valor: int | float | str
    opcoes: list[int | float | str] | None = None


@dataclass
class Info:
    id: str
    nome: str
    descricao: str = ""
    dados: str = "regiao"
    params: list[Param] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def _tipo(s: str) -> int | float | str:
    s = s.strip()
    for conv in (int, float):
        try:
            return conv(s)
        except ValueError:
            pass
    return s


def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.strip().lower())
                   if unicodedata.category(c) != "Mn")


def parse_header(text: str, file_stem: str) -> Info:
    info = Info(id=file_stem, nome=file_stem)
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if not line.startswith("#"):
            break
        m = _KEY_RE.match(line)
        if not m:
            continue
        chave, valor = m.group(1), m.group(2)
        if chave == "Receita":
            if valor:
                info.nome = valor
        elif chave == "Descrição":
            info.descricao = valor
        elif chave == "Dados":
            d = _sem_acento(valor)
            if d in DADOS_VALIDOS:
                info.dados = d
            else:
                info.avisos.append(f"Dados desconhecido: «{valor}» (uso «região»)")
        else:
            pm = _PARAM_RE.match(line)
            if not pm:
                info.avisos.append(f"Linha de parâmetro mal formada: «{line}»")
                continue
            opcoes = None
            if pm.group(3) is not None:
                opcoes = [_tipo(o) for o in pm.group(3).split(",") if o.strip()]
            nome, valor = pm.group(1), _tipo(pm.group(2))
            if opcoes and valor not in opcoes:
                # o formulário mostraria a 1.ª opção e a receita receberia o valor inicial:
                # o valor inicial passa a ser a 1.ª opção, para se ver o que se envia
                info.avisos.append(f"O valor inicial de «{nome}» ({valor}) não está entre as "
                                   f"opções ({', '.join(map(str, opcoes))}): foi acrescentado "
                                   "à lista.")
                opcoes = [valor, *opcoes]
            info.params.append(Param(nome, valor, opcoes))
    return info
