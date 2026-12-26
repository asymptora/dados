"""O tipo de uma falha, para o aviso dizer de quem ela é.

- rede: a fonte não respondeu;
- esquema: a fonte respondeu com algo que não passa na conferência;
- interno: o coletor parou por outro motivo.
"""

from __future__ import annotations

import http.client
import urllib.error

from .baixar import ErroDeRede
from .esquema import ErroDeEsquema

REDE, ESQUEMA, INTERNO = "rede", "esquema", "interno"
_DE_REDE = (ErroDeRede, urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException)


def descrever(erro: Exception) -> dict:
    """{"tipo", "mensagem"} de um erro da coleta."""
    if isinstance(erro, ErroDeEsquema):
        return {"tipo": ESQUEMA, "mensagem": str(erro)}
    if isinstance(erro, ErroDeRede):
        return {"tipo": REDE, "mensagem": str(erro)}
    tipo = REDE if isinstance(erro, _DE_REDE) else INTERNO
    return {"tipo": tipo, "mensagem": f"{type(erro).__name__}: {erro}"}
