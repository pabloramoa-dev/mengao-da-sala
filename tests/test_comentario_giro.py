from unittest.mock import patch

from src.flamengo import comentario_giro


def test_publica_so_comentario_revisado_por_outro_modelo():
    pauta = {"titulo": "Flamengo treina antes da estreia", "tema": "jogo", "rumor": False}
    sugestao = {"opiniao": "Eu quero intensidade desde o começo. O sofá já é meu setor de descanso.",
               "pergunta": "Você começaria pressionando ou guardaria energia para o segundo tempo?"}
    ambiente = {"OPENROUTER_API_KEY": "teste", "CLOUDFLARE_AI_API_TOKEN": "teste",
                "CLOUDFLARE_AI_FREE_CONFIRMED": "true", "CLOUDFLARE_ACCOUNT_ID": "1" * 32}
    with patch.dict("os.environ", ambiente, clear=True):
        with patch.object(comentario_giro, "consultar", side_effect=[sugestao, {"aprovado": True}]) as pedir:
            resultado = comentario_giro.gerar(pauta)
            assert resultado["opiniao"] == sugestao["opiniao"]
            assert resultado["autor"].endswith(":free")
            assert [chamada.args[0] for chamada in pedir.call_args_list] == ["OpenRouter", "Cloudflare"]
        with patch.object(comentario_giro, "consultar", side_effect=[sugestao, {"aprovado": False}]):
            assert comentario_giro.gerar(pauta) is None
        inventado = {"opiniao": "Liderar o ranking enfeita a sala, mas a torcida quer mesmo é o tri da América.",
                     "pergunta": "Você trocaria o topo do ranking por 1 título da Copa do Brasil?"}
        with patch.object(comentario_giro, "consultar", side_effect=[inventado]) as pedir:
            assert comentario_giro.gerar(pauta) is None
            assert [chamada.args[0] for chamada in pedir.call_args_list] == ["OpenRouter"]
    with patch.dict("os.environ", {}, clear=True):
        with patch.object(comentario_giro, "consultar") as pedir:
            assert comentario_giro.gerar(pauta) is None
            pedir.assert_not_called()


def test_dados_novos_aceita_so_o_que_esta_na_pauta():
    base = {"titulo": "CBF divulga Ranking Nacional de Clubes para 2027", "resumo": "Flamengo é tetracampeão da Libertadores"}
    assert comentario_giro.dados_novos("O ranking de 2027 não ganha jogo.", base) == []
    assert comentario_giro.dados_novos("Quero o penta e 3 pontos.", base) == ["penta", "3"]
    assert comentario_giro.dados_novos("Tetracampeão não se acomoda.", base) == []
