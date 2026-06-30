from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, HttpUrl

from services.video_analyzer import analisar_link_video, analisar_html_enviado


app = FastAPI(
    title="API - Analisador de Vídeos",
    version="1.2.0",
    description=(
        "API local para analisar páginas próprias/autorizadas, renderizar HTML quando necessário "
        "e retornar links diretos de mídia encontrados."
    ),
)


class AnaliseUrlRequest(BaseModel):
    url: HttpUrl
    usar_ffprobe: bool = False
    usar_navegador: bool = Field(
        default=True,
        description="Usa Playwright/Chromium para renderizar a página e capturar vídeos carregados por JavaScript.",
    )
    segundos_navegador: int = Field(default=30, ge=1, le=30)


class AnaliseHtmlRequest(BaseModel):
    html: str = Field(min_length=1)
    url_base: str = ""
    nome_arquivo: str = "html_enviado.html"
    usar_ffprobe: bool = False


@app.get("/api/status")
def status() -> dict[str, Any]:
    return {
        "status": "online",
        "servico": "analisador_video_links",
        "uso": "páginas próprias/autorizadas com mídia exposta como .mp4, .webm, .m3u8 ou .mpd",
    }


@app.post("/api/analisar-url")
def analisar_url(payload: AnaliseUrlRequest) -> dict[str, Any]:
    resultado = analisar_link_video(
        str(payload.url),
        usar_ffprobe=payload.usar_ffprobe,
        usar_playwright=payload.usar_navegador,
        segundos_playwright=payload.segundos_navegador,
    )
    if not resultado.get("sucesso"):
        raise HTTPException(status_code=400, detail=resultado)
    return resultado


@app.post("/api/analisar-html")
def analisar_html(payload: AnaliseHtmlRequest) -> dict[str, Any]:
    resultado = analisar_html_enviado(
        html=payload.html,
        nome_arquivo=payload.nome_arquivo,
        url_base=payload.url_base,
        usar_ffprobe=payload.usar_ffprobe,
    )
    if not resultado.get("sucesso"):
        raise HTTPException(status_code=400, detail=resultado)
    return resultado
