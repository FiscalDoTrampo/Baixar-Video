from __future__ import annotations

from pathlib import Path
from typing import Any

import streamlit as st

from services.video_analyzer import analisar_link_video, formatar_tamanho
from services.video_downloader import (
    baixar_trecho_video,
    ffmpeg_disponivel,
    obter_opcoes_resolucao,
)
from utils.style import aplicar_estilo


TEMPO_BUSCA_SEGUNDOS = 30
DURACAO_MAXIMA_CORTE_SEGUNDOS = 600


st.set_page_config(
    page_title="Baixar trecho de vídeo",
    page_icon="🎥",
    layout="centered",
)

aplicar_estilo()

st.markdown('<div class="main-title">Baixar trecho de vídeo</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="subtitle">Cole o link, escolha o vídeo encontrado e informe o trecho que deseja baixar.</div>',
    unsafe_allow_html=True,
)

if "resultado_analise" not in st.session_state:
    st.session_state.resultado_analise = None

if "resultado_download" not in st.session_state:
    st.session_state.resultado_download = None

if "url_analisada" not in st.session_state:
    st.session_state.url_analisada = ""


def formatar_tempo_usuario(segundos: int) -> str:
    """Retorna o tempo no formato simples usado na tela: 0minutos00segundos."""
    segundos = max(0, int(segundos))
    minutos, resto_segundos = divmod(segundos, 60)
    return f"{minutos}minutos{resto_segundos:02d}segundos"


def montar_resultado_para_video_html(video_html: dict[str, Any]) -> dict[str, Any]:
    """Converte um vídeo encontrado na página para o formato usado no download."""
    return {
        "url_original": video_html.get("url", ""),
        "headers": {
            "url_final": video_html.get("url", ""),
            "content_type": video_html.get("type", ""),
        },
        "hls": video_html.get("hls"),
        "dash": video_html.get("dash"),
    }


def nome_video(video: dict[str, Any], indice: int) -> str:
    formato = video.get("formato") or "Vídeo"
    resolucao = video.get("resolucao") or ""

    partes = [f"Vídeo {indice + 1}", str(formato)]
    if resolucao:
        partes.append(str(resolucao))

    return " - ".join(partes)


def link_original_parece_video(resultado: dict[str, Any]) -> bool:
    headers = resultado.get("headers", {}) or {}
    content_type = str(headers.get("content_type", "")).lower()
    formato = str(headers.get("formato_por_content_type", "")).lower()
    formato_extensao = str(resultado.get("formato_por_extensao", "")).lower()

    return (
        content_type.startswith("video/")
        or "hls" in formato
        or "dash" in formato
        or "mp4" in formato_extensao
        or "webm" in formato_extensao
        or "mov" in formato_extensao
        or "m3u8" in formato_extensao
        or "mpd" in formato_extensao
    )


def preparar_opcoes_qualidade(resultado_para_download: dict[str, Any]) -> list[dict[str, str]]:
    """Monta as opções de qualidade, mantendo variantes HLS e redimensionamento de saída."""
    opcoes = obter_opcoes_resolucao(resultado_para_download)
    return [opcao for opcao in opcoes if opcao.get("url")]


def nome_qualidade(opcao: dict[str, str], indice: int) -> str:
    origem = opcao.get("origem")
    resolucao = opcao.get("resolucao") or ""

    if origem == "hls_variante" and resolucao and resolucao != "Não informado":
        return f"Qualidade {resolucao}"

    if origem == "redimensionar":
        return opcao.get("label") or f"Redimensionar para {resolucao}"

    if origem == "original":
        return "Original / automático"

    return opcao.get("label") or f"Opção {indice + 1}"


def indice_padrao_720p(opcoes_qualidade: list[dict[str, str]]) -> int:
    """Seleciona 720p por padrão quando existir.

    Prioridade:
    1. Variante HLS 720p real, quando a página fornece essa qualidade.
    2. Redimensionamento de saída para 1280x720, quando o vídeo é link direto.
    3. Primeira opção disponível.
    """
    for indice, opcao in enumerate(opcoes_qualidade):
        origem = str(opcao.get("origem", "")).lower()
        resolucao = str(opcao.get("resolucao", "")).lower()
        label = str(opcao.get("label", "")).lower()

        if origem == "hls_variante" and ("720" in resolucao or "720p" in label):
            return indice

    for indice, opcao in enumerate(opcoes_qualidade):
        origem = str(opcao.get("origem", "")).lower()
        resolucao = str(opcao.get("resolucao", "")).lower()
        label = str(opcao.get("label", "")).lower()

        if origem == "redimensionar" and (resolucao == "1280x720" or "720p" in label):
            return indice

    return 0


def mostrar_download(resultado_download: dict[str, Any]) -> None:
    if not resultado_download.get("sucesso"):
        st.error(resultado_download.get("erro", "Não foi possível gerar o vídeo."))
        return

    caminho = Path(resultado_download["arquivo"])
    tamanho_arquivo = formatar_tamanho(str(caminho.stat().st_size))
    inicio = formatar_tempo_usuario(resultado_download.get("inicio_segundos", 0))
    duracao = formatar_tempo_usuario(resultado_download.get("duracao_segundos", 0))

    st.success("Trecho gerado com sucesso.")
    st.write(f"Arquivo: **{caminho.name}**")
    st.write(f"Tamanho: **{tamanho_arquivo}**")
    st.write(f"Início: **{inicio}** | Duração: **{duracao}**")

    with open(caminho, "rb") as arquivo:
        st.download_button(
            label="Baixar vídeo gerado",
            data=arquivo.read(),
            file_name=caminho.name,
            mime="video/mp4",
            width="stretch",
        )


url = st.text_input(
    "Cole o link do vídeo ou da página",
    placeholder="https://site.com/pagina-com-video ou https://site.com/video.mp4",
)

buscar = st.button("Buscar vídeos", type="primary", width="stretch")

if buscar:
    st.session_state.resultado_analise = None
    st.session_state.resultado_download = None
    st.session_state.url_analisada = url.strip()

    if not url.strip():
        st.error("Cole um link para continuar.")
    else:
        with st.spinner("Buscando vídeos na página..."):
            resultado = analisar_link_video(
                url.strip(),
                usar_ffprobe=False,
                usar_playwright=True,
                segundos_playwright=TEMPO_BUSCA_SEGUNDOS,
            )
            st.session_state.resultado_analise = resultado

        if resultado.get("sucesso"):
            videos = (resultado.get("videos_html", {}) or {}).get("videos", [])
            if videos:
                st.success(f"Encontrado(s) {len(videos)} vídeo(s).")
            elif link_original_parece_video(resultado):
                st.success("Link de vídeo encontrado.")
            else:
                st.warning("A busca terminou, mas nenhum vídeo direto foi encontrado nesse link.")
        else:
            st.error(resultado.get("erro", "Não foi possível analisar o link."))

resultado = st.session_state.resultado_analise

if resultado:
    headers = resultado.get("headers", {}) or {}
    plataforma = resultado.get("plataforma", {}) or {}
    status = headers.get("status_code")
    videos_html = (resultado.get("videos_html", {}) or {}).get("videos", [])
    content_type = str(headers.get("content_type", "")).lower()

    if plataforma.get("detectada") and not plataforma.get("download_suportado"):
        st.error(plataforma.get("motivo"))
    elif status in {401, 403}:
        st.error("Esse link exige autenticação ou foi bloqueado pelo servidor.")
    elif "text/html" in content_type and not videos_html:
        st.info(
            "Nenhum vídeo direto foi encontrado nessa página. "
            "O app não acessa conteúdo protegido por login, DRM ou player bloqueado."
        )
    else:
        st.divider()
        st.subheader("Editar vídeo selecionado")

        resultado_para_download = resultado
        video_escolhido: dict[str, Any] | None = None

        if videos_html:
            indice_video = st.selectbox(
                "Vídeo encontrado",
                options=list(range(len(videos_html))),
                format_func=lambda indice: nome_video(videos_html[indice], indice),
            )
            video_escolhido = videos_html[int(indice_video)]
            resultado_para_download = montar_resultado_para_video_html(video_escolhido)
        elif link_original_parece_video(resultado):
            st.info("O próprio link informado será usado como vídeo selecionado.")
        else:
            st.error("Não há um vídeo válido para cortar nesse resultado.")
            st.stop()

        with st.expander("Ver link do vídeo selecionado"):
            link_midia = (resultado_para_download.get("headers", {}) or {}).get("url_final") or resultado_para_download.get("url_original", "")
            st.code(link_midia or "Link não identificado", language="text")

        opcoes_qualidade = preparar_opcoes_qualidade(resultado_para_download)
        if not opcoes_qualidade:
            st.error("Nenhuma URL de vídeo válida foi encontrada para gerar o corte.")
            st.stop()

        if len(opcoes_qualidade) > 1:
            indice_qualidade = st.selectbox(
                "Qualidade",
                options=list(range(len(opcoes_qualidade))),
                index=indice_padrao_720p(opcoes_qualidade),
                format_func=lambda indice: nome_qualidade(opcoes_qualidade[indice], indice),
            )
            opcao_escolhida = opcoes_qualidade[int(indice_qualidade)]
        else:
            opcao_escolhida = opcoes_qualidade[0]

        col_inicio, col_duracao = st.columns(2)

        with col_inicio:
            inicio_segundos = st.number_input(
                "Começar em qual segundo?",
                min_value=0,
                max_value=86400,
                value=0,
                step=1,
            )
            st.caption(formatar_tempo_usuario(int(inicio_segundos)))

        with col_duracao:
            duracao_segundos = st.number_input(
                "Baixar por quantos segundos?",
                min_value=1,
                max_value=DURACAO_MAXIMA_CORTE_SEGUNDOS,
                value=10,
                step=1,
            )
            st.caption(formatar_tempo_usuario(int(duracao_segundos)))

        autorizado = st.checkbox(
            "Tenho autorização para baixar esse trecho de vídeo.",
            value=False,
        )

        ffmpeg_ok = ffmpeg_disponivel()
        if not ffmpeg_ok:
            st.warning("FFmpeg não encontrado. Instale o FFmpeg para conseguir gerar o vídeo.")

        gerar = st.button("Gerar trecho", type="primary", width="stretch")

        if gerar:
            st.session_state.resultado_download = None

            if not autorizado:
                st.error("Confirme que você tem autorização para baixar o trecho.")
            elif not ffmpeg_ok:
                st.error("FFmpeg não encontrado. Instale o FFmpeg antes de gerar o vídeo.")
            else:
                url_download = opcao_escolhida.get("url", "")
                resolucao = opcao_escolhida.get("resolucao", "Original")
                aplicar_redimensionamento = opcao_escolhida.get("origem") == "redimensionar"

                try:
                    with st.spinner("Gerando o trecho do vídeo..."):
                        resultado_download = baixar_trecho_video(
                            url_video=url_download,
                            inicio_segundos=int(inicio_segundos),
                            duracao_segundos=int(duracao_segundos),
                            resolucao=resolucao,
                            aplicar_redimensionamento=aplicar_redimensionamento,
                        )
                        st.session_state.resultado_download = resultado_download
                except Exception as erro:
                    st.session_state.resultado_download = {
                        "sucesso": False,
                        "erro": str(erro),
                    }

        resultado_download = st.session_state.resultado_download
        if resultado_download:
            st.divider()
            mostrar_download(resultado_download)
