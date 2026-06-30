from __future__ import annotations

import json
import re
import subprocess
import time
from html import unescape as html_unescape
from typing import Any
from urllib.parse import unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup


VIDEO_EXTENSOES = {
    ".mp4": "MP4",
    ".webm": "WEBM",
    ".mov": "MOV",
    ".mkv": "MKV",
    ".avi": "AVI",
    ".flv": "FLV",
    ".m4v": "M4V",
}

HLS_EXTENSOES = {
    ".m3u8": "HLS / M3U8",
}

DASH_EXTENSOES = {
    ".mpd": "DASH / MPD",
}

TODAS_EXTENSOES_MIDIA = {
    **VIDEO_EXTENSOES,
    **HLS_EXTENSOES,
    **DASH_EXTENSOES,
}

CONTENT_TYPES_VIDEO = {
    "video/mp4": "MP4",
    "video/webm": "WEBM",
    "video/quicktime": "MOV",
    "video/x-matroska": "MKV",
    "video/x-msvideo": "AVI",
    "application/vnd.apple.mpegurl": "HLS / M3U8",
    "application/x-mpegurl": "HLS / M3U8",
    "audio/mpegurl": "HLS / M3U8",
    "application/dash+xml": "DASH / MPD",
}

HEADERS_PADRAO = {
    "User-Agent": "Mozilla/5.0 VideoAnalyzer/1.0",
    "Accept": "*/*",
}

# Plataformas que não serão tratadas como link direto de mídia.
# O app aceita HTML comum/próprio que exponha .mp4/.webm/.m3u8/.mpd.
DOMINIOS_PLATAFORMA_PAGINA = {
    "youtube.com": "YouTube",
    "www.youtube.com": "YouTube",
    "m.youtube.com": "YouTube",
    "youtu.be": "YouTube",
}

ATRIBUTOS_URL_MIDIA = [
    "src",
    "href",
    "content",
    "data-src",
    "data-video",
    "data-video-src",
    "data-url",
    "data-hls",
    "data-mp4",
    "data-file",
    "data-player",
    "data-stream",
]

REGEX_URL_MIDIA = re.compile(
    r"(?:https?:)?//[^\s'\"<>\)\]]+?\.(?:mp4|webm|mov|mkv|avi|flv|m4v|m3u8|mpd)(?:\?[^\s'\"<>\)\]]*)?",
    re.IGNORECASE,
)

REGEX_SAVED_FROM_URL = re.compile(
    r"saved\s+from\s+url=\(\d+\)(https?://[^\s<>]+)",
    re.IGNORECASE,
)


def identificar_plataforma_pagina(url: str) -> dict[str, Any]:
    """Identifica links de plataformas que não devem ser tratados como mídia direta."""
    parsed = urlparse(url)
    dominio = parsed.netloc.lower().split(":")[0]
    plataforma = DOMINIOS_PLATAFORMA_PAGINA.get(dominio)

    if not plataforma:
        return {
            "detectada": False,
            "plataforma": None,
            "download_suportado": True,
            "motivo": "Não é uma plataforma bloqueada pelo app.",
        }

    return {
        "detectada": True,
        "plataforma": plataforma,
        "download_suportado": False,
        "motivo": (
            f"O link informado é uma página do {plataforma}, não um arquivo de vídeo direto. "
            "Este app não extrai mídia dessa plataforma. Use links diretos próprios, .m3u8 ou .mpd autorizados."
        ),
    }


def validar_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    except Exception:
        return False


def caminho_url_sem_query(url: str) -> str:
    return unquote(urlparse(url).path.lower())


def detectar_por_extensao(url: str) -> str:
    caminho = caminho_url_sem_query(url)
    for extensao, formato in TODAS_EXTENSOES_MIDIA.items():
        if caminho.endswith(extensao):
            return formato
    return "Não identificado pela extensão"


def url_parece_midia(url: str) -> bool:
    if not url:
        return False
    valor = url.strip()
    if valor.startswith(("data:", "blob:", "javascript:", "#")):
        return False
    return detectar_por_extensao(valor) != "Não identificado pela extensão"


def detectar_content_type(content_type: str) -> str:
    content_type_limpo = content_type.lower().split(";")[0].strip()
    for tipo, formato in CONTENT_TYPES_VIDEO.items():
        if tipo in content_type_limpo:
            return formato
    if content_type_limpo.startswith("video/"):
        return f"Vídeo genérico ({content_type_limpo})"
    if "text/html" in content_type_limpo:
        return "Página HTML"
    return "Não identificado pelo Content-Type"


def consultar_headers(url: str) -> dict[str, Any]:
    try:
        resposta = requests.head(
            url,
            allow_redirects=True,
            timeout=15,
            headers=HEADERS_PADRAO,
        )
        metodo_utilizado = "HEAD"

        if resposta.status_code in {403, 405} or not resposta.headers:
            resposta = requests.get(
                url,
                allow_redirects=True,
                timeout=15,
                headers={**HEADERS_PADRAO, "Range": "bytes=0-2048"},
                stream=True,
            )
            metodo_utilizado = "GET parcial"

        content_type = resposta.headers.get("Content-Type", "")
        content_length = resposta.headers.get("Content-Length", "")
        accept_ranges = resposta.headers.get("Accept-Ranges", "")
        server = resposta.headers.get("Server", "")
        cache_control = resposta.headers.get("Cache-Control", "")

        return {
            "sucesso": True,
            "metodo_utilizado": metodo_utilizado,
            "status_code": resposta.status_code,
            "url_final": resposta.url,
            "content_type": content_type,
            "content_length": content_length,
            "accept_ranges": accept_ranges,
            "server": server,
            "cache_control": cache_control,
            "formato_por_content_type": detectar_content_type(content_type),
        }

    except requests.RequestException as erro:
        return {"sucesso": False, "erro": str(erro)}


def baixar_html(url: str) -> dict[str, Any]:
    try:
        resposta = requests.get(
            url,
            allow_redirects=True,
            timeout=20,
            headers={
                **HEADERS_PADRAO,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )
        resposta.raise_for_status()

        return {
            "sucesso": True,
            "url_final": resposta.url,
            "html": resposta.text,
            "status_code": resposta.status_code,
            "content_type": resposta.headers.get("Content-Type", ""),
        }
    except requests.RequestException as erro:
        return {"sucesso": False, "erro": str(erro)}


def normalizar_url_midia(url_base: str, valor: str | None) -> str:
    if not valor:
        return ""

    valor = html_unescape(str(valor)).strip().strip("'\"")
    valor = valor.replace("\\/", "/").replace("\\u002F", "/").replace("\\u002f", "/")
    valor = valor.replace("\\u003A", ":").replace("\\u003a", ":")

    if not valor or valor.startswith(("data:", "blob:", "javascript:", "#")):
        return ""

    if valor.startswith("//"):
        return "https:" + valor

    if url_base:
        return urljoin(url_base, valor)

    return valor


def montar_label_video(candidato: dict[str, Any], indice: int) -> str:
    formato = candidato.get("formato") or "Vídeo"
    resolucao = candidato.get("resolucao") or ""
    origem = candidato.get("origem") or "HTML"
    texto = candidato.get("texto") or ""

    partes = [f"{indice}. {formato}"]
    if resolucao:
        partes.append(str(resolucao))
    if texto:
        partes.append(str(texto)[:60])
    partes.append(f"origem: {origem}")
    return " | ".join(partes)


def adicionar_candidato(
    candidatos: list[dict[str, Any]],
    vistos: set[str],
    url_base: str,
    valor_url: str | None,
    origem: str,
    tag: str = "",
    tipo: str = "",
    texto: str = "",
    resolucao: str = "",
    forcar_midia: bool = False,
) -> None:
    url_midia = normalizar_url_midia(url_base, valor_url)
    if not url_midia:
        return

    parece_midia = url_parece_midia(url_midia)
    formato_por_tipo = detectar_content_type(tipo or "") if tipo else "Não identificado pelo Content-Type"
    tipo_indica_midia = formato_por_tipo not in {"Não identificado pelo Content-Type", "Página HTML"}

    if not parece_midia and not forcar_midia and not tipo_indica_midia:
        return

    # Remove barras invertidas ou aspas perdidas de regex em HTML/JS.
    url_midia = url_midia.rstrip("\\'\".,;")

    if url_midia in vistos:
        return

    vistos.add(url_midia)
    formato = detectar_por_extensao(url_midia)
    if formato == "Não identificado pela extensão" and tipo_indica_midia:
        formato = formato_por_tipo

    candidatos.append(
        {
            "url": url_midia,
            "formato": formato,
            "origem": origem,
            "tag": tag,
            "type": tipo or "Não informado",
            "texto": texto.strip()[:120] if texto else "",
            "resolucao": resolucao,
            "hls": None,
            "dash": None,
        }
    )


def extrair_resolucao_de_tag(tag: Any) -> str:
    width = tag.get("width") or tag.get("data-width") or tag.get("data-w")
    height = tag.get("height") or tag.get("data-height") or tag.get("data-h")
    if width and height:
        return f"{width}x{height}"

    for attr in ["res", "data-res", "data-quality", "label", "size"]:
        valor = tag.get(attr)
        if valor:
            return str(valor)
    return ""


def gerar_variacoes_texto_para_busca(texto: str) -> list[str]:
    variacoes: list[str] = []

    def add(valor: str) -> None:
        if valor and valor not in variacoes:
            variacoes.append(valor)

    add(texto)
    add(html_unescape(texto))

    texto_js = texto.replace("\\/", "/").replace("\\u002F", "/").replace("\\u002f", "/")
    texto_js = texto_js.replace("\\u003A", ":").replace("\\u003a", ":")
    texto_js = texto_js.replace("\\u0026", "&")
    add(texto_js)
    add(html_unescape(texto_js))

    try:
        add(unquote(texto))
        add(unquote(texto_js))
    except Exception:
        pass

    return variacoes


def extrair_urls_midia_de_texto(texto: str) -> list[str]:
    urls: list[str] = []
    vistos: set[str] = set()

    for variacao in gerar_variacoes_texto_para_busca(texto):
        for match in REGEX_URL_MIDIA.findall(variacao):
            url = match.strip().rstrip("\\'\".,;")
            if url.startswith("//"):
                url = "https:" + url
            if url and url not in vistos:
                vistos.add(url)
                urls.append(url)

    return urls


def finalizar_labels_videos(candidatos: list[dict[str, Any]]) -> None:
    for indice, candidato in enumerate(candidatos, start=1):
        candidato["label"] = montar_label_video(candidato, indice)


def mesclar_videos_html(base: dict[str, Any], extra: dict[str, Any], origem_extra: str = "") -> dict[str, Any]:
    videos_base = list(base.get("videos") or [])
    vistos = {video.get("url") for video in videos_base if video.get("url")}

    for video in extra.get("videos") or []:
        url = video.get("url")
        if not url or url in vistos:
            continue
        if origem_extra:
            video = dict(video)
            video["origem"] = f"{video.get('origem', '')} / {origem_extra}".strip(" / ")
        videos_base.append(video)
        vistos.add(url)

    finalizar_labels_videos(videos_base)
    base = dict(base)
    base["videos"] = videos_base
    base["quantidade"] = len(videos_base)
    return base


def extrair_url_base_de_html_salvo(html: str) -> str:
    match = REGEX_SAVED_FROM_URL.search(html[:3000])
    if match:
        return html_unescape(match.group(1)).strip()
    return ""


def encontrar_videos_em_html_texto(
    html: str,
    url_base: str = "",
    origem_html: str = "HTML informado",
    seguir_iframes: bool = False,
) -> dict[str, Any]:
    """Localiza URLs diretas de mídia em um HTML já carregado.

    Suporta HTML salvo no navegador, HTML colado/uploadado e páginas comuns.
    Não remove DRM, não autentica e não interpreta blobs protegidos.
    """
    if not html:
        return {"sucesso": False, "erro": "HTML vazio.", "videos": [], "quantidade": 0}

    url_base_detectada = url_base or extrair_url_base_de_html_salvo(html)
    soup = BeautifulSoup(html, "html.parser")

    candidatos: list[dict[str, Any]] = []
    vistos: set[str] = set()

    # <video src="..."> e <video><source src="..."></video>
    for video in soup.find_all("video"):
        poster = video.get("poster", "")
        texto = video.get("title") or video.get("aria-label") or video.get_text(" ", strip=True)
        resolucao = extrair_resolucao_de_tag(video)
        adicionar_candidato(
            candidatos,
            vistos,
            url_base_detectada,
            video.get("src"),
            origem="tag <video>",
            tag="video",
            tipo=video.get("type", ""),
            texto=texto or poster,
            resolucao=resolucao,
        )

        for source in video.find_all("source"):
            adicionar_candidato(
                candidatos,
                vistos,
                url_base_detectada,
                source.get("src"),
                origem="tag <video><source>",
                tag="source",
                tipo=source.get("type", ""),
                texto=source.get("title") or texto,
                resolucao=extrair_resolucao_de_tag(source) or resolucao,
            )

    # <source> fora de <video>
    for source in soup.find_all("source"):
        adicionar_candidato(
            candidatos,
            vistos,
            url_base_detectada,
            source.get("src"),
            origem="tag <source>",
            tag="source",
            tipo=source.get("type", ""),
            texto=source.get("title", ""),
            resolucao=extrair_resolucao_de_tag(source),
        )

    # <a href="video.mp4">
    for link in soup.find_all("a"):
        adicionar_candidato(
            candidatos,
            vistos,
            url_base_detectada,
            link.get("href"),
            origem="link <a>",
            tag="a",
            tipo="link",
            texto=link.get_text(" ", strip=True),
            resolucao=extrair_resolucao_de_tag(link),
        )

    # Metatags: og:video, twitter:player:stream etc.
    for meta in soup.find_all("meta"):
        nome = (meta.get("property") or meta.get("name") or "").lower()
        content = meta.get("content")
        if any(chave in nome for chave in ["video", "player:stream", "og:video", "twitter:player"]):
            adicionar_candidato(
                candidatos,
                vistos,
                url_base_detectada,
                content,
                origem=f"meta {nome}",
                tag="meta",
                tipo=meta.get("type", ""),
            )

    # Atributos comuns de players próprios: data-video, data-src, data-hls, etc.
    for tag in soup.find_all(True):
        for atributo in ATRIBUTOS_URL_MIDIA:
            valor = tag.get(atributo)
            adicionar_candidato(
                candidatos,
                vistos,
                url_base_detectada,
                valor,
                origem=f"atributo {atributo}",
                tag=tag.name,
                tipo=tag.get("type", ""),
                texto=tag.get("title") or tag.get("aria-label") or "",
                resolucao=extrair_resolucao_de_tag(tag),
            )

    # JSON-LD VideoObject: contentUrl geralmente é a mídia direta.
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        texto_script = script.string or script.get_text(" ", strip=True)
        if not texto_script:
            continue
        try:
            dados = json.loads(texto_script)
        except Exception:
            dados = None

        def caminhar_json(obj: Any) -> None:
            if isinstance(obj, dict):
                for chave in ["contentUrl", "embedUrl", "url"]:
                    valor = obj.get(chave)
                    adicionar_candidato(
                        candidatos,
                        vistos,
                        url_base_detectada,
                        valor,
                        origem=f"JSON-LD {chave}",
                        tag="script",
                        texto=str(obj.get("name") or obj.get("description") or ""),
                    )
                for valor in obj.values():
                    caminhar_json(valor)
            elif isinstance(obj, list):
                for item in obj:
                    caminhar_json(item)

        caminhar_json(dados)

    # Último recurso: URLs absolutas/protocol-relative escapadas em scripts/HTML.
    for match in extrair_urls_midia_de_texto(html):
        adicionar_candidato(
            candidatos,
            vistos,
            url_base_detectada,
            match,
            origem="regex HTML/script",
            tag="html",
        )

    # Iframes próprios/comuns: apenas se solicitado e houver URL base válida.
    if seguir_iframes and url_base_detectada:
        for iframe in soup.find_all("iframe")[:8]:
            iframe_src = normalizar_url_midia(url_base_detectada, iframe.get("src"))
            if not iframe_src or identificar_plataforma_pagina(iframe_src).get("detectada"):
                continue
            try:
                resultado_iframe = encontrar_videos_em_html(iframe_src, profundidade=1, seguir_iframes=False)
                for video_iframe in resultado_iframe.get("videos", []):
                    adicionar_candidato(
                        candidatos,
                        vistos,
                        url_base_detectada,
                        video_iframe.get("url"),
                        origem=f"iframe {iframe_src}",
                        tag="iframe",
                        texto=video_iframe.get("texto", ""),
                        resolucao=video_iframe.get("resolucao", ""),
                    )
            except Exception:
                pass

    # Para cada candidato HLS/DASH, tenta enriquecer com variantes.
    for candidato in candidatos:
        url = candidato.get("url", "")
        formato = candidato.get("formato", "")
        if formato == "HLS / M3U8":
            candidato["hls"] = analisar_hls(url)
        elif formato == "DASH / MPD":
            candidato["dash"] = analisar_dash(url)

    finalizar_labels_videos(candidatos)
    return {
        "sucesso": True,
        "origem_html": origem_html,
        "url_base": url_base_detectada,
        "videos": candidatos,
        "quantidade": len(candidatos),
    }


def encontrar_videos_em_html(url_pagina: str, profundidade: int = 0, seguir_iframes: bool = True) -> dict[str, Any]:
    """Baixa uma página HTML e localiza URLs diretas de mídia expostas nela."""
    html_resp = baixar_html(url_pagina)
    if not html_resp.get("sucesso"):
        return {
            "sucesso": False,
            "erro": html_resp.get("erro", "Não foi possível baixar o HTML."),
            "videos": [],
            "quantidade": 0,
        }

    resultado = encontrar_videos_em_html_texto(
        html=html_resp.get("html", ""),
        url_base=html_resp.get("url_final", url_pagina),
        origem_html="HTML baixado por URL",
        seguir_iframes=seguir_iframes and profundidade < 1,
    )
    resultado["status_code"] = html_resp.get("status_code")
    resultado["content_type"] = html_resp.get("content_type")
    return resultado


def coletar_urls_midia_do_dom_playwright(page: Any, url_base: str) -> dict[str, Any]:
    """Coleta URLs de mídia expostas no DOM renderizado e no Performance API.

    Esta função não acessa áreas privadas nem remove proteção. Ela apenas lê o que
    a página já disponibilizou para o navegador durante a renderização.
    """
    try:
        dados = page.evaluate(
            """
            () => {
                const urls = [];
                const add = (url, origem, extra = {}) => {
                    if (!url || typeof url !== 'string') return;
                    urls.push({ url, origem, ...extra });
                };

                document.querySelectorAll('video').forEach((video, index) => {
                    add(video.currentSrc, 'DOM video.currentSrc', { tag: 'video', indice: index });
                    add(video.src, 'DOM video.src', { tag: 'video', indice: index });
                    video.querySelectorAll('source').forEach((source, sourceIndex) => {
                        add(source.src || source.getAttribute('src'), 'DOM video source', {
                            tag: 'source',
                            indice: `${index}.${sourceIndex}`,
                            type: source.type || source.getAttribute('type') || ''
                        });
                    });
                });

                document.querySelectorAll('source').forEach((source, index) => {
                    add(source.src || source.getAttribute('src'), 'DOM source', {
                        tag: 'source',
                        indice: index,
                        type: source.type || source.getAttribute('type') || ''
                    });
                });

                const attrs = ['src','href','content','data-src','data-video','data-video-src','data-url','data-hls','data-mp4','data-file','data-stream'];
                document.querySelectorAll('*').forEach((el, index) => {
                    for (const attr of attrs) {
                        const val = el.getAttribute && el.getAttribute(attr);
                        if (val) add(val, `DOM atributo ${attr}`, { tag: el.tagName ? el.tagName.toLowerCase() : '', indice: index });
                    }
                });

                if (window.performance && performance.getEntriesByType) {
                    performance.getEntriesByType('resource').forEach((entry) => {
                        add(entry.name, 'Performance resource', {
                            tag: 'performance',
                            initiatorType: entry.initiatorType || ''
                        });
                    });
                }

                return urls;
            }
            """
        )
    except Exception as erro:
        return {"sucesso": False, "erro": str(erro), "videos": [], "quantidade": 0}

    candidatos: list[dict[str, Any]] = []
    vistos: set[str] = set()

    for item in dados or []:
        adicionar_candidato(
            candidatos,
            vistos,
            url_base,
            item.get("url"),
            origem=item.get("origem", "DOM renderizado"),
            tag=item.get("tag", "dom"),
            tipo=item.get("type") or item.get("initiatorType") or "",
            forcar_midia=False,
        )

    finalizar_labels_videos(candidatos)
    return {"sucesso": True, "videos": candidatos, "quantidade": len(candidatos)}


def encontrar_videos_com_playwright(url_pagina: str, segundos_espera: int = 8) -> dict[str, Any]:
    """Renderiza a página como navegador e captura URLs de mídia expostas.

    Útil para páginas próprias/autorizadas que carregam vídeo por JavaScript.
    Não faz login, não remove DRM e não contorna proteção. Apenas lê DOM, HTML
    renderizado, responses de rede e recursos carregados pelo navegador.
    """
    try:
        from playwright.sync_api import sync_playwright
    except Exception as erro:
        return {
            "sucesso": False,
            "erro": f"Playwright não disponível: {erro}",
            "videos": [],
            "quantidade": 0,
        }

    candidatos: list[dict[str, Any]] = []
    vistos: set[str] = set()

    def adicionar_url_capturada(url: str, origem: str, tipo: str = "", tag: str = "network") -> None:
        adicionar_candidato(
            candidatos,
            vistos,
            url_pagina,
            url,
            origem=origem,
            tag=tag,
            tipo=tipo,
            forcar_midia=False,
        )

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            context = browser.new_context(
                viewport={"width": 1366, "height": 900},
                locale="pt-BR",
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                extra_http_headers={
                    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
                },
            )
            page = context.new_page()

            def capturar_response(response: Any) -> None:
                try:
                    url = response.url
                    content_type = response.headers.get("content-type", "")
                    if url_parece_midia(url) or detectar_content_type(content_type) != "Não identificado pelo Content-Type":
                        adicionar_url_capturada(url, "rede Playwright", content_type, "network")
                except Exception:
                    pass

            def capturar_request(request: Any) -> None:
                try:
                    url = request.url
                    if url_parece_midia(url):
                        adicionar_url_capturada(url, "request Playwright", "", "network")
                except Exception:
                    pass

            page.on("response", capturar_response)
            page.on("request", capturar_request)

            page.goto(url_pagina, wait_until="domcontentloaded", timeout=45000)

            # Espera inicial para hidratação de aplicações React/Vue/Next/etc.
            page.wait_for_timeout(2500)

            # Em muitos sites o vídeo só carrega depois que a área entra em viewport.
            for posicao in [0, 300, 700, 1200, 0]:
                try:
                    page.evaluate(f"window.scrollTo(0, {posicao})")
                    page.wait_for_timeout(900)
                except Exception:
                    pass

            # Tenta iniciar lazy-load sem depender de classes específicas.
            try:
                page.evaluate(
                    """
                    () => {
                        document.querySelectorAll('video').forEach(v => {
                            try { v.load && v.load(); } catch(e) {}
                            try { v.dispatchEvent(new Event('mouseover', { bubbles: true })); } catch(e) {}
                        });
                    }
                    """
                )
            except Exception:
                pass

            page.wait_for_timeout(max(1, int(segundos_espera)) * 1000)

            # Coleta DOM + Performance API após renderização.
            resultado_dom_exec = coletar_urls_midia_do_dom_playwright(page, url_pagina)
            html_renderizado = page.content()

            context.close()
            browser.close()

        resultado = {"sucesso": True, "videos": candidatos, "quantidade": len(candidatos)}
        resultado = mesclar_videos_html(resultado, resultado_dom_exec, origem_extra="DOM/Performance")

        resultado_dom_html = encontrar_videos_em_html_texto(
            html_renderizado,
            url_base=url_pagina,
            origem_html="HTML renderizado por Playwright",
            seguir_iframes=False,
        )
        resultado = mesclar_videos_html(resultado, resultado_dom_html, origem_extra="HTML renderizado")
        resultado["metodo"] = "playwright_browser_api"
        return resultado

    except Exception as erro:
        finalizar_labels_videos(candidatos)
        return {
            "sucesso": False,
            "erro": str(erro),
            "videos": candidatos,
            "quantidade": len(candidatos),
            "metodo": "playwright_browser_api",
        }

def analisar_hls(url: str) -> dict[str, Any]:
    try:
        resposta = requests.get(url, timeout=15, headers=HEADERS_PADRAO)
        resposta.raise_for_status()
        conteudo = resposta.text

        if "#EXTM3U" not in conteudo:
            return {"eh_hls": False, "mensagem": "O conteúdo não parece ser uma playlist HLS válida."}

        variantes = []
        linhas = conteudo.splitlines()
        for indice, linha in enumerate(linhas):
            if linha.startswith("#EXT-X-STREAM-INF"):
                resolucao = extrair_regex(r"RESOLUTION=([^,]+)", linha)
                bandwidth = extrair_regex(r"BANDWIDTH=([^,]+)", linha)
                codecs = extrair_regex(r'CODECS="([^"]+)"', linha)
                proxima_url = ""
                if indice + 1 < len(linhas):
                    proxima_linha = linhas[indice + 1].strip()
                    if proxima_linha and not proxima_linha.startswith("#"):
                        proxima_url = urljoin(url, proxima_linha)
                variantes.append(
                    {
                        "resolucao": resolucao or "Não informado",
                        "bandwidth": bandwidth or "Não informado",
                        "codecs": codecs or "Não informado",
                        "url_stream": proxima_url or "Não informado",
                    }
                )

        return {
            "eh_hls": True,
            "tipo_playlist": "Master playlist" if variantes else "Media playlist",
            "quantidade_variantes": len(variantes),
            "variantes": variantes,
        }
    except requests.RequestException as erro:
        return {"eh_hls": False, "erro": str(erro)}


def analisar_dash(url: str) -> dict[str, Any]:
    try:
        resposta = requests.get(url, timeout=15, headers=HEADERS_PADRAO)
        resposta.raise_for_status()
        conteudo = resposta.text

        if "<MPD" not in conteudo:
            return {"eh_dash": False, "mensagem": "O conteúdo não parece ser um manifesto DASH válido."}

        representacoes = re.findall(r"<Representation\b[^>]*>", conteudo)
        videos = 0
        audios = 0
        resolucoes = []

        for rep in representacoes:
            if "width=" in rep or "height=" in rep:
                videos += 1
                largura = extrair_regex(r'width="(\d+)"', rep)
                altura = extrair_regex(r'height="(\d+)"', rep)
                if largura and altura:
                    resolucoes.append(f"{largura}x{altura}")
            elif "audio" in rep.lower():
                audios += 1

        return {
            "eh_dash": True,
            "quantidade_representacoes": len(representacoes),
            "representacoes_video_estimadas": videos,
            "representacoes_audio_estimadas": audios,
            "resolucoes_encontradas": sorted(set(resolucoes)),
        }
    except requests.RequestException as erro:
        return {"eh_dash": False, "erro": str(erro)}


def extrair_regex(padrao: str, texto: str) -> str | None:
    resultado = re.search(padrao, texto)
    return resultado.group(1) if resultado else None


def analisar_com_ffprobe(url: str) -> dict[str, Any]:
    comando = ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", url]
    try:
        resultado = subprocess.run(
            comando,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=25,
        )
        if resultado.returncode != 0:
            return {"sucesso": False, "erro": resultado.stderr or "ffprobe não conseguiu analisar o link."}
        dados = json.loads(resultado.stdout)
        return {"sucesso": True, "dados": dados, "resumo": resumir_ffprobe(dados)}
    except FileNotFoundError:
        return {
            "sucesso": False,
            "erro": "ffprobe não encontrado. Instale o FFmpeg para análise avançada de codec, duração e resolução.",
        }
    except subprocess.TimeoutExpired:
        return {"sucesso": False, "erro": "Tempo limite excedido ao executar ffprobe."}
    except Exception as erro:
        return {"sucesso": False, "erro": str(erro)}


def resumir_ffprobe(dados: dict[str, Any]) -> dict[str, Any]:
    formato = dados.get("format", {})
    streams = dados.get("streams", [])
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})

    duracao = formato.get("duration")
    bitrate = formato.get("bit_rate")
    return {
        "container": formato.get("format_name", "Não informado"),
        "duracao_segundos": round(float(duracao), 2) if duracao else "Não informado",
        "bitrate": bitrate or "Não informado",
        "codec_video": video_stream.get("codec_name", "Não informado"),
        "largura": video_stream.get("width", "Não informado"),
        "altura": video_stream.get("height", "Não informado"),
        "fps": video_stream.get("r_frame_rate", "Não informado"),
        "codec_audio": audio_stream.get("codec_name", "Não informado"),
        "canais_audio": audio_stream.get("channels", "Não informado"),
        "sample_rate_audio": audio_stream.get("sample_rate", "Não informado"),
    }


def formatar_tamanho(bytes_texto: str) -> str:
    if not bytes_texto:
        return "Não informado"
    try:
        tamanho = int(bytes_texto)
    except ValueError:
        return "Não informado"

    unidades = ["B", "KB", "MB", "GB", "TB"]
    valor = float(tamanho)
    for unidade in unidades:
        if valor < 1024:
            return f"{valor:.2f} {unidade}"
        valor /= 1024
    return f"{valor:.2f} PB"


def enriquecer_resultado_direto(resultado: dict[str, Any], usar_ffprobe: bool = False) -> dict[str, Any]:
    headers = resultado.get("headers", {}) or {}
    url_final = headers.get("url_final") or resultado.get("url_original", "")
    formato_extensao = detectar_por_extensao(url_final)
    formato_content_type = headers.get("formato_por_content_type", "")

    eh_hls = formato_extensao == "HLS / M3U8" or formato_content_type == "HLS / M3U8"
    eh_dash = formato_extensao == "DASH / MPD" or formato_content_type == "DASH / MPD"

    if eh_hls:
        resultado["hls"] = analisar_hls(url_final)
    if eh_dash:
        resultado["dash"] = analisar_dash(url_final)
    if usar_ffprobe:
        resultado["ffprobe"] = analisar_com_ffprobe(url_final)

    return resultado


def analisar_html_enviado(
    html: str,
    nome_arquivo: str = "arquivo.html",
    url_base: str = "",
    usar_ffprobe: bool = False,
) -> dict[str, Any]:
    """Analisa um arquivo HTML enviado no aplicativo."""
    url_base_detectada = url_base or extrair_url_base_de_html_salvo(html)
    videos_html = encontrar_videos_em_html_texto(
        html=html,
        url_base=url_base_detectada,
        origem_html=nome_arquivo,
        seguir_iframes=False,
    )

    return {
        "sucesso": True,
        "origem": "upload_html",
        "url_original": url_base_detectada or nome_arquivo,
        "formato_por_extensao": "Página HTML enviada",
        "headers": {
            "sucesso": True,
            "metodo_utilizado": "Arquivo local",
            "status_code": "Arquivo local",
            "url_final": url_base_detectada or nome_arquivo,
            "content_type": "text/html; origem=upload",
            "content_length": str(len(html.encode("utf-8", errors="ignore"))),
            "accept_ranges": "Não aplicável",
            "server": "Arquivo HTML enviado",
            "cache_control": "Não aplicável",
            "formato_por_content_type": "Página HTML",
        },
        "plataforma": identificar_plataforma_pagina(url_base_detectada) if url_base_detectada else {},
        "hls": None,
        "dash": None,
        "ffprobe": None,
        "videos_html": videos_html,
        "validacao": {
            "html_com_videos": videos_html.get("quantidade", 0) > 0,
            "quantidade_videos": videos_html.get("quantidade", 0),
        },
    }


def analisar_link_video(
    url: str,
    usar_ffprobe: bool = False,
    usar_playwright: bool = False,
    segundos_playwright: int = 8,
) -> dict[str, Any]:
    if not validar_url(url):
        return {"sucesso": False, "erro": "URL inválida. Informe um link iniciado com http:// ou https://."}

    plataforma = identificar_plataforma_pagina(url)
    formato_extensao = detectar_por_extensao(url)
    headers = consultar_headers(url)

    resultado: dict[str, Any] = {
        "sucesso": True,
        "origem": "url",
        "url_original": url,
        "formato_por_extensao": formato_extensao,
        "headers": headers,
        "plataforma": plataforma,
        "hls": None,
        "dash": None,
        "ffprobe": None,
        "videos_html": {"sucesso": True, "videos": [], "quantidade": 0},
        "validacao": {},
    }

    if not headers.get("sucesso"):
        return resultado

    url_final = headers.get("url_final", url)
    content_type = str(headers.get("content_type", "")).lower()
    formato_content_type = headers.get("formato_por_content_type", "")

    resultado = enriquecer_resultado_direto(resultado, usar_ffprobe=usar_ffprobe)

    eh_html = "text/html" in content_type or formato_content_type == "Página HTML"
    if eh_html and not (plataforma.get("detectada") and not plataforma.get("download_suportado")):
        videos_html = encontrar_videos_em_html(url_final)
        if usar_playwright:
            videos_playwright = encontrar_videos_com_playwright(url_final, segundos_espera=segundos_playwright)
            videos_html = mesclar_videos_html(videos_html, videos_playwright, origem_extra="Playwright")
        resultado["videos_html"] = videos_html

    resultado["validacao"] = {
        "eh_html": eh_html,
        "html_com_videos": (resultado.get("videos_html", {}) or {}).get("quantidade", 0) > 0,
        "quantidade_videos": (resultado.get("videos_html", {}) or {}).get("quantidade", 0),
        "plataforma_bloqueada": plataforma.get("detectada") and not plataforma.get("download_suportado"),
    }

    return resultado
