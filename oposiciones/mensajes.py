"""Texto de los avisos de Telegram (parse_mode=HTML)."""
from html import escape

LIMITE = 4000          # Telegram admite 4096; se deja margen
MAX_TITULO = 350
MAX_PAGINAS = 6

ICONOS = {"seguimiento": "📌", "alta": "🔴", "media": "🟡"}
GRUPOS = [
    ("seguimiento", "📌 <b>Seguimientos</b>"),
    ("alta", "🔴 <b>Prioridad alta</b> (informática + C1)"),
    ("media", "🟡 <b>Prioridad media</b> (informática)"),
]
NOMBRES = {"BOE": "BOE", "BOCM": "BOCM", "LEGANES": "Tablón de Leganés"}
ICONO_ESTADO = {"ok": "✅", "sin_boletin": "➖", "pendiente": "⏳", "error": "⚠️"}


def _estado_fuente(fuente, entradas, nuevos=0):
    if not entradas:
        return f"➖ {NOMBRES.get(fuente, fuente)}: nada que revisar"

    peor = "error" if any(e == "error" for _, e, _ in entradas) else entradas[-1][1]
    icono = ICONO_ESTADO.get(peor, "•")

    if fuente == "LEGANES" and peor == "ok":
        # El número de edictos del tablón no aporta nada: solo si hay algo nuevo
        if nuevos:
            detalle = f"{nuevos} novedad(es) sobre oposiciones de informática"
        else:
            detalle = "No hay nuevas noticias sobre oposiciones de informática"
    elif len(entradas) == 1:
        detalle = entradas[0][2]
    else:
        detalle = "; ".join(f"{f:%d/%m} {d}" for f, _, d in entradas)

    return f"{icono} {NOMBRES.get(fuente, fuente)}: {escape(detalle)}"


def _palabras(coincidencia):
    prefijo = "pág. BOE" if coincidencia.documento.fuente == "BOE" else "pág."
    partes = []

    for palabra in coincidencia.palabras:
        paginas = coincidencia.paginas.get(palabra)
        if paginas:
            lista = ", ".join(str(p) for p in paginas[:MAX_PAGINAS])
            if len(paginas) > MAX_PAGINAS:
                lista += "…"
            partes.append(f"{escape(palabra)} ({prefijo} {lista})")
        else:
            partes.append(escape(palabra))

    return ", ".join(partes)


def bloque(coincidencia, fecha_informe=None):
    documento = coincidencia.documento
    titulo = documento.titulo
    if len(titulo) > MAX_TITULO:
        titulo = titulo[:MAX_TITULO].rstrip() + "…"

    cabecera = f"{ICONOS[coincidencia.prioridad]} <b>{NOMBRES.get(documento.fuente, documento.fuente)}</b>"
    if documento.organismo:
        cabecera += f" · {escape(documento.organismo)}"
    if fecha_informe and documento.fecha != fecha_informe:
        cabecera += f" · {documento.fecha:%d/%m/%Y}"

    lineas = [cabecera, f"<i>{escape(titulo)}</i>", f"📍 Fase: {escape(coincidencia.fase)}"]

    if coincidencia.seguimientos:
        lineas.append("👁 Sigues: " + escape("; ".join(coincidencia.seguimientos)))
    if coincidencia.palabras:
        lineas.append("🔑 " + _palabras(coincidencia))

    enlaces = []
    if documento.url_html:
        texto_enlace = "Tablón" if documento.fuente == "LEGANES" else "Anuncio"
        enlaces.append(f'<a href="{escape(documento.url_html)}">{texto_enlace}</a>')
    if documento.url_pdf:
        enlaces.append(f'<a href="{escape(documento.url_pdf)}">PDF</a>')
    if enlaces:
        lineas.append("🔗 " + " · ".join(enlaces))

    return "\n".join(lineas)


def construir(informe, horas_reintento=None, titulo="📋 <b>Oposiciones</b>"):
    """Lista de mensajes (cada uno ≤ LIMITE) con el resultado de la revisión."""
    cabecera = [f"{titulo} · {informe.fecha:%d/%m/%Y}"]
    for fuente, entradas in informe.estados.items():
        nuevos = sum(1 for c in informe.coincidencias if c.documento.fuente == fuente)
        cabecera.append(_estado_fuente(fuente, entradas, nuevos))

    if informe.fallidas and horas_reintento:
        cabecera.append(f"🔁 Se reintentará: {', '.join(NOMBRES.get(f, f) for f in informe.fallidas)}"
                        f" a las {horas_reintento}")

    bloques = []
    if not informe.coincidencias:
        cabecera.append("\nNo hay nada nuevo.")
    else:
        cabecera.append(f"\n<b>{len(informe.coincidencias)}</b> anuncio(s) nuevo(s)")
        for prioridad, titulo_grupo in GRUPOS:
            del_grupo = [c for c in informe.coincidencias if c.prioridad == prioridad]
            if not del_grupo:
                continue
            bloques.append(titulo_grupo)
            bloques += [bloque(c, informe.fecha) for c in del_grupo]

    return trocear(["\n".join(cabecera)] + bloques)


def trocear(bloques, limite=LIMITE):
    """Junta bloques en mensajes sin partir ninguno (salvo que uno solo no quepa)."""
    mensajes = []
    actual = ""

    for texto in bloques:
        if len(texto) > limite:
            texto = texto[:limite - 1] + "…"

        candidato = f"{actual}\n\n{texto}" if actual else texto
        if len(candidato) > limite:
            mensajes.append(actual)
            actual = texto
        else:
            actual = candidato

    if actual:
        mensajes.append(actual)
    return mensajes
