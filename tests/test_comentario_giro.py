from unittest.mock import patch

from src.flamengo import comentario_giro


def test_publica_so_comentario_revisado_por_outro_modelo():
    pauta = {"titulo": "Flamengo treina antes da estreia", "tema": "jogo", "rumor": False}
    sugestao = {"opiniao": "Eu quero intensidade desde o começo. O sofá já é meu setor de descanso.",
               "pergunta": "Você começaria pressionando ou guardaria energia para o segundo tempo?"}
    with patch.object(comentario_giro.ia, "providers", return_value=["gemini", "groq"]), \
         patch.object(comentario_giro.ia, "ask", side_effect=[sugestao, {"aprovado": True}]) as pedir:
        resultado = comentario_giro.gerar(pauta)
        assert resultado["opiniao"] == sugestao["opiniao"]
        assert resultado["autor"] != resultado["revisor"]
        assert [chamada.args[0] for chamada in pedir.call_args_list] == ["gemini", "groq"]

    with patch.object(comentario_giro.ia, "providers", return_value=["gemini", "groq"]), \
         patch.object(comentario_giro.ia, "ask", side_effect=[sugestao, {"aprovado": False}] * 2):
        assert comentario_giro.gerar(pauta) is None
