from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


PASTA_DOWNLOADS = Path("downloads")
DURACAO_MAXIMA_SEGUNDOS = 600


DOMINIOS_PAGINA_NAO_DIRETA = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
}


def validar_link_download_suportado(url_video: str) -> tuple[bool, str]:
    parsed = urlparse(url_video)
    dominio = parsed.netloc.lower().split(":")[0]

    if dominio in DOMINIOS_PAGINA_NAO_DIRETA:
        return (
            False,
            "O link informado é uma página do YouTube, não um link direto de mídia. "
            "Este aplicativo aceita link direto .mp4/.webm/.mov ou manifesto .m3u8/.mpd acessível e autorizado.",
        )

    return True, ""


def ffmpeg_disponivel() -> bool:
    """Retorna True quando o executável ffmpeg está disponível no PATH."""
    return shutil.which("ffmpeg") is not None


def normalizar_nome_arquivo(texto: str) -> str:
    texto = texto.strip().lower()
    texto = re.sub(r"[^a-z0-9_-]+", "_", texto)
    texto = re.sub(r"_+", "_", texto).strip("_")
    return texto or "video"


def limitar_duracao(segundos: int) -> int:
    if segundos <= 0:
        raise ValueError("A duração precisa ser maior que zero.")

    if segundos > DURACAO_MAXIMA_SEGUNDOS:
        raise ValueError(
            f"A duração máxima permitida nesta versão é de {DURACAO_MAXIMA_SEGUNDOS} segundos."
        )

    return segundos


def extrair_altura_resolucao(resolucao: str | None) -> int | None:
    """Extrai a altura de uma resolução no formato 1280x720."""
    if not resolucao:
        return None

    match = re.search(r"(\d{2,5})x(\d{2,5})", resolucao)
    if not match:
        return None

    return int(match.group(2))


def obter_url_final(resultado_analise: dict[str, Any]) -> str:
    headers = resultado_analise.get("headers", {}) or {}
    return headers.get("url_final") or resultado_analise.get("url_original") or ""


def obter_opcoes_resolucao(resultado_analise: dict[str, Any]) -> list[dict[str, str]]:
    """Monta opções de resolução para a tela.

    Para HLS master playlist, usa as variantes encontradas.
    Para link direto, DASH ou HLS sem variantes, retorna apenas a URL original/final.
    """
    url_final = obter_url_final(resultado_analise)

    opcoes: list[dict[str, str]] = [
        {
            "label": "Original / automático",
            "resolucao": "Original",
            "url": url_final,
            "origem": "original",
        }
    ]

    hls = resultado_analise.get("hls") or {}
    variantes = hls.get("variantes") or []

    for variante in variantes:
        resolucao = str(variante.get("resolucao") or "Não informado")
        url_stream = str(variante.get("url_stream") or "")
        bandwidth = str(variante.get("bandwidth") or "Não informado")

        if not url_stream or url_stream == "Não informado":
            continue

        label = f"{resolucao} | bandwidth {bandwidth}"

        opcoes.append(
            {
                "label": label,
                "resolucao": resolucao,
                "url": url_stream,
                "origem": "hls_variante",
            }
        )

    # Opções de redimensionamento da saída.
    # Útil quando o link direto não oferece variantes de qualidade.
    # Nesses casos o FFmpeg recodifica o trecho para a altura selecionada.
    if url_final:
        for label, resolucao in [
            ("Redimensionar saída para 360p", "640x360"),
            ("Redimensionar saída para 480p", "854x480"),
            ("Redimensionar saída para 720p", "1280x720"),
            ("Redimensionar saída para 1080p", "1920x1080"),
        ]:
            opcoes.append(
                {
                    "label": label,
                    "resolucao": resolucao,
                    "url": url_final,
                    "origem": "redimensionar",
                }
            )

    # Remove duplicados por URL + label, preservando a ordem.
    vistos = set()
    opcoes_unicas = []
    for opcao in opcoes:
        chave = (opcao.get("url"), opcao.get("label"))
        if chave not in vistos:
            vistos.add(chave)
            opcoes_unicas.append(opcao)

    return opcoes_unicas


def montar_nome_saida(url: str, duracao: int, resolucao: str) -> Path:
    PASTA_DOWNLOADS.mkdir(parents=True, exist_ok=True)

    parsed = urlparse(url)
    nome_base = Path(parsed.path).stem or "video"
    nome_base = normalizar_nome_arquivo(nome_base)
    resolucao_base = normalizar_nome_arquivo(resolucao.replace("x", "_"))
    timestamp = int(time.time())

    return PASTA_DOWNLOADS / f"{nome_base}_{resolucao_base}_{duracao}s_{timestamp}.mp4"


def executar_ffmpeg(comando: list[str], timeout: int = 900) -> dict[str, Any]:
    try:
        resultado = subprocess.run(
            comando,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
        )

        return {
            "sucesso": resultado.returncode == 0,
            "stdout": resultado.stdout,
            "stderr": resultado.stderr,
            "returncode": resultado.returncode,
        }

    except subprocess.TimeoutExpired:
        return {
            "sucesso": False,
            "erro": "Tempo limite excedido ao executar o FFmpeg.",
        }

    except Exception as erro:
        return {
            "sucesso": False,
            "erro": str(erro),
        }


def baixar_trecho_video(
    url_video: str,
    duracao_segundos: int,
    inicio_segundos: int = 0,
    resolucao: str = "Original",
    aplicar_redimensionamento: bool = False,
) -> dict[str, Any]:
    """Baixa um trecho de vídeo usando FFmpeg.

    Requisitos:
    - O link precisa ser direto, HLS/M3U8 ou DASH/MPD acessível publicamente.
    - Não remove DRM, não autentica, não contorna login e não quebra proteção.
    """
    if not ffmpeg_disponivel():
        return {
            "sucesso": False,
            "erro": "FFmpeg não encontrado. Instale o FFmpeg e deixe o comando ffmpeg disponível no PATH.",
        }

    duracao_segundos = limitar_duracao(int(duracao_segundos))
    inicio_segundos = max(0, int(inicio_segundos))

    if not url_video:
        return {
            "sucesso": False,
            "erro": "URL de vídeo vazia ou inválida.",
        }

    link_suportado, mensagem_link = validar_link_download_suportado(url_video)
    if not link_suportado:
        return {
            "sucesso": False,
            "erro": mensagem_link,
        }

    caminho_saida = montar_nome_saida(url_video, duracao_segundos, resolucao)

    altura = extrair_altura_resolucao(resolucao) if aplicar_redimensionamento else None

    if altura:
        comando = [
            "ffmpeg",
            "-y",
            "-ss",
            str(inicio_segundos),
            "-i",
            url_video,
            "-t",
            str(duracao_segundos),
            "-vf",
            f"scale=-2:{altura}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(caminho_saida),
        ]
    else:
        comando = [
            "ffmpeg",
            "-y",
            "-ss",
            str(inicio_segundos),
            "-i",
            url_video,
            "-t",
            str(duracao_segundos),
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(caminho_saida),
        ]

    resultado = executar_ffmpeg(comando)

    # Alguns fluxos não aceitam cópia direta para MP4. Tenta transcodificar como fallback.
    if not resultado.get("sucesso") and not altura:
        comando_fallback = [
            "ffmpeg",
            "-y",
            "-ss",
            str(inicio_segundos),
            "-i",
            url_video,
            "-t",
            str(duracao_segundos),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(caminho_saida),
        ]
        resultado = executar_ffmpeg(comando_fallback)
        comando = comando_fallback

    if not resultado.get("sucesso"):
        return {
            "sucesso": False,
            "erro": resultado.get("erro") or resultado.get("stderr") or "FFmpeg não conseguiu gerar o trecho.",
            "comando": " ".join(comando),
        }

    if not caminho_saida.exists() or caminho_saida.stat().st_size == 0:
        return {
            "sucesso": False,
            "erro": "O arquivo de saída não foi gerado ou ficou vazio.",
            "comando": " ".join(comando),
        }

    return {
        "sucesso": True,
        "arquivo": str(caminho_saida),
        "nome_arquivo": caminho_saida.name,
        "tamanho_bytes": caminho_saida.stat().st_size,
        "duracao_segundos": duracao_segundos,
        "inicio_segundos": inicio_segundos,
        "resolucao": resolucao,
        "comando": " ".join(comando),
    }
