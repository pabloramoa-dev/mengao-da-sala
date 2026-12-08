from datetime import datetime, timedelta, timezone

from src.flamengo import estado, quadros, redacao
from src.flamengo.render import personagens_v4


def test_edicoes_priorizam_noticias_distintas_e_preservam_a_pergunta():
    agora = datetime(2026, 12, 8, 21, tzinfo=timezone.utc)
    primeira = dict(titulo="Flamengo anuncia renovação de contrato",
                    veiculo_principal="Fonte A", link_principal="https://exemplo.org/renovacao",
                    links=["https://exemplo.org/renovacao"], quando=agora.isoformat(),
                    nota=20, rumor=False, tema="mercado")
    repetida = dict(primeira, link_principal="https://exemplo.net/renovacao",
                    links=["https://exemplo.net/renovacao"])
    segunda = dict(primeira, titulo="Flamengo negocia contratação de atacante",
                   link_principal="https://exemplo.org/atacante", links=[], nota=10, rumor=True)
    velha = dict(segunda, nota=30, quando=(agora - timedelta(hours=25)).isoformat())

    assert next(redacao.pautas_ineditas([velha, segunda, primeira], [], agora)) == primeira
    dia = agora.astimezone(redacao.BRT).date()
    manha = redacao.montar(primeira, dia, 8)
    recibos = [dict(noticia=manha["noticia"], atualizado_em=agora.isoformat(), status="publicado")]
    assert list(redacao.pautas_ineditas([velha, repetida, segunda], recibos, agora)) == [segunda]

    noite = quadros.dirigir(redacao.montar(segunda, dia, 18))
    assert estado.chave("", manha) != estado.chave("", noite)
    assert "rumor" in noite["batidas"][0]["fala"]
    assert noite["batidas"][1]["tipo"] == "pergunta"
    assert noite["batidas"][1]["fala"].endswith("?")
    assert noite["batidas"][-1]["tipo"] == "cta"
    assert "BIA" in personagens_v4.bia("neutra", "repouso")
    assert "BIRA" in personagens_v4.bira("neutra", "repouso")
