from youtube_live_chat_reader.web_ui import PAGE


def test_web_panel_is_in_portuguese_and_explains_basic_steps() -> None:
    assert "Chat da Live" in PAGE
    assert "Conectar e ler comentários" in PAGE
    assert "Cole o endereço da transmissão" in PAGE
    assert "Comentários da transmissão" in PAGE
    assert "não escreve, apaga nem modera" in PAGE
