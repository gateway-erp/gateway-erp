"""Envío de mails desde la app (presupuestos).

El envío real NO es por SMTP: Render bloquea a nivel de red los puertos
salientes de SMTP (25/465/587 — confirmado con un diagnóstico, incluso
contra smtp.gmail.com), así que se usa la API HTTP de Postmark (puerto 443,
nunca bloqueado). Después, se deja además una copia en la carpeta "Sent"
del buzón vía IMAP APPEND (puerto 993, ese sí abierto) para que se vea
igual que si el operador lo hubiera mandado a mano desde Outlook o la
webmail.

Se usa Postmark (y no Brevo, que se probó primero) porque Brevo agrega
automáticamente un link de "Darse de baja" / header List-Unsubscribe a
TODOS los mails en planes no-Enterprise, incluidos los transaccionales —
nada profesional en un mail de presupuesto, y si el cliente lo toca queda
bloqueado para futuros envíos. Postmark no agrega ese link en su stream
transaccional salvo que uno mismo lo pida.

Configuración por variables de entorno (no hay nada hardcodeado a propósito):
    POSTMARK_API_TOKEN  Server API Token de Postmark (Servers → tu server → API Tokens)
    MAIL_ADDRESS         la casilla remitente (ej. administracion@gateway.com.ar;
                          tiene que estar verificada como "Sender Signature"
                          o con el dominio autenticado en Postmark)
    MAIL_FROM_NOMBRE      nombre que se muestra como remitente (opcional, default "Gateway")

    -- para la copia en "Enviados" (opcional; si falta, el mail se manda igual) --
    MAIL_PASSWORD     contraseña de esa casilla
    MAIL_IMAP_HOST    servidor IMAP (ej. xj000030.ferozo.com)
    MAIL_IMAP_PORT    puerto IMAP (993 = SSL)
    MAIL_SENT_FOLDER  nombre de la carpeta "Enviados"/"Sent" (cPanel suele usar "INBOX.Sent")
"""
import os
import time
import email
import socket
import base64
import imaplib
import contextlib
import requests
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.header import decode_header
from email.utils import parsedate_to_datetime

_MESES_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
             "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _fecha_imap(dt):
    """Formato de fecha que entiende el criterio SINCE de IMAP (RFC 3501),
    en inglés sí o sí — no depende del locale del sistema."""
    return f"{dt.day:02d}-{_MESES_EN[dt.month - 1]}-{dt.year}"


@contextlib.contextmanager
def _solo_ipv4():
    """Fuerza resolución IPv4. El contenedor de Render no tiene salida por
    IPv6 y algunos hosts de mail publican un registro AAAA — sin este parche
    la conexión falla con 'Network is unreachable' al intentar la ruta IPv6
    antes de probar IPv4. El hostname original se sigue usando para la
    verificación del certificado TLS, solo se filtra la familia de red."""
    original = socket.getaddrinfo
    def solo_ipv4(host, port, family=0, type=0, proto=0, flags=0):
        return original(host, port, socket.AF_INET, type, proto, flags)
    socket.getaddrinfo = solo_ipv4
    try:
        yield
    finally:
        socket.getaddrinfo = original


def _limpiar(s):
    return str(s or "").strip().strip("'\"“”‘’").strip()


def _config():
    return {
        "api_token":   os.environ.get("POSTMARK_API_TOKEN", ""),
        "email":       os.environ.get("MAIL_ADDRESS", ""),
        "from_nombre": os.environ.get("MAIL_FROM_NOMBRE", "Gateway"),
        "password":    os.environ.get("MAIL_PASSWORD", ""),
        "imap_host":   os.environ.get("MAIL_IMAP_HOST", ""),
        "imap_port":   int(os.environ.get("MAIL_IMAP_PORT", "993")),
        "sent_folder": os.environ.get("MAIL_SENT_FOLDER", "INBOX.Sent"),
    }


def configurado():
    c = _config()
    return bool(c["api_token"] and c["email"])


def listar_carpetas_imap():
    """Diagnostico: lista las carpetas IMAP reales del buzon y sus flags
    (ej. \\Sent), para saber cual es la que un cliente como Outlook toma
    como "Elementos enviados" de verdad."""
    cfg = _config()
    with imaplib.IMAP4_SSL(cfg["imap_host"], cfg["imap_port"]) as imap:
        imap.login(cfg["email"], cfg["password"])
        typ, data = imap.list()
        if typ != "OK":
            return []
        out = []
        for linea in data:
            out.append(linea.decode(errors="replace"))
        return out


def enviar_mail(destinatarios, asunto, cuerpo, adjunto_path=None, adjunto_nombre=None,
                 in_reply_to=None):
    """Envía un mail vía la API de Postmark y, si puede, deja una copia en
    "Enviados" por IMAP.

    Si se pasa `in_reply_to` (el Message-ID del mail original del cliente,
    con los < > incluidos), el mail sale como respuesta real de ese hilo
    (headers In-Reply-To/References) en vez de como un mail nuevo suelto —
    así Gmail/Outlook lo agrupan en la misma conversación.

    Lanza RuntimeError si falta configurar POSTMARK_API_TOKEN / MAIL_ADDRESS.
    """
    cfg = _config()
    if not configurado():
        raise RuntimeError(
            "El envío de mails todavía no está configurado (faltan las variables "
            "de entorno POSTMARK_API_TOKEN / MAIL_ADDRESS)."
        )

    destinatarios = [_limpiar(d) for d in destinatarios]
    destinatarios = [d for d in destinatarios if d]

    payload = {
        "From": f'{cfg["from_nombre"]} <{cfg["email"]}>',
        "To": ", ".join(destinatarios),
        "Subject": asunto,
        "TextBody": cuerpo,
        "MessageStream": "outbound",
    }
    if in_reply_to:
        payload["Headers"] = [
            {"Name": "In-Reply-To", "Value": in_reply_to},
            {"Name": "References", "Value": in_reply_to},
        ]

    adjunto_bytes = None
    if adjunto_path:
        with open(adjunto_path, "rb") as f:
            adjunto_bytes = f.read()
        payload["Attachments"] = [{
            "Name": adjunto_nombre or os.path.basename(adjunto_path),
            "Content": base64.b64encode(adjunto_bytes).decode("ascii"),
            "ContentType": "application/pdf",
        }]

    resp = requests.post(
        "https://api.postmarkapp.com/email",
        headers={
            "X-Postmark-Server-Token": cfg["api_token"],
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        json=payload,
        timeout=20,
    )
    if resp.status_code >= 300:
        raise RuntimeError(f"Postmark rechazó el envío ({resp.status_code}): {resp.text}")

    # Copia en "Enviados" — opcional, solo si hay credenciales IMAP cargadas.
    if cfg["password"] and cfg["imap_host"]:
        try:
            msg = EmailMessage()
            msg["From"]    = cfg["email"]
            msg["To"]      = ", ".join(destinatarios)
            msg["Subject"] = asunto
            if in_reply_to:
                msg["In-Reply-To"] = in_reply_to
                msg["References"]  = in_reply_to
            msg.set_content(cuerpo)
            if adjunto_bytes:
                msg.add_attachment(
                    adjunto_bytes, maintype="application", subtype="pdf",
                    filename=adjunto_nombre or "adjunto.pdf",
                )
            with _solo_ipv4():
                with imaplib.IMAP4_SSL(cfg["imap_host"], cfg["imap_port"]) as imap:
                    imap.login(cfg["email"], cfg["password"])
                    imap.append(
                        cfg["sent_folder"], "\\Seen",
                        imaplib.Time2Internaldate(time.time()), msg.as_bytes(),
                    )
        except Exception as e:
            # El mail ya salió por Brevo — que no se haya podido guardar la
            # copia en Enviados no debería reportarse como un error de envío.
            print(f"[mailer] No se pudo guardar copia en '{cfg['sent_folder']}': {e}")

    return True


def _decodificar_header(valor):
    if not valor:
        return ""
    partes = decode_header(valor)
    out = []
    for texto, enc in partes:
        if isinstance(texto, bytes):
            out.append(texto.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(texto)
    return "".join(out)


def _parsear_headers(msg_data):
    """A partir de la respuesta de un FETCH de headers, arma la lista de
    {message_id, asunto, remitente, fecha} (con un campo interno _sort)."""
    resultados = []
    for parte in msg_data:
        if not isinstance(parte, tuple):
            continue
        headers = email.message_from_bytes(parte[1])
        message_id = (headers.get("Message-ID") or "").strip()
        if not message_id:
            continue
        try:
            fecha = parsedate_to_datetime(headers.get("Date"))
        except Exception:
            fecha = None
        resultados.append({
            "message_id": message_id,
            "asunto":     _decodificar_header(headers.get("Subject")),
            "remitente":  _decodificar_header(headers.get("From")),
            "fecha":      fecha.isoformat() if fecha else "",
            "_sort":      fecha.timestamp() if fecha else 0,
        })
    return resultados


def _con_inbox(func):
    """Abre conexión IMAP, selecciona Entrada de solo lectura y llama a
    func(imap). Devuelve [] si falta configurar IMAP o algo falla — nunca
    debe bloquear el envío del mail por esto."""
    cfg = _config()
    if not (cfg["password"] and cfg["imap_host"]):
        return []
    try:
        with _solo_ipv4():
            with imaplib.IMAP4_SSL(cfg["imap_host"], cfg["imap_port"]) as imap:
                imap.login(cfg["email"], cfg["password"])
                imap.select("INBOX", readonly=True)
                return func(imap)
    except Exception as e:
        print(f"[mailer] No se pudo consultar la bandeja de Entrada: {e}")
        return []


def _ordenar_y_limpiar(lista, limite):
    lista.sort(key=lambda x: x["_sort"], reverse=True)
    for item in lista:
        item.pop("_sort", None)
    return lista[:limite]


def bandeja_reciente(dias=7, limite=300):
    """Mails recibidos en Entrada en los últimos `dias` días, sin filtrar
    por remitente — para elegir a cuál responder dentro del mismo hilo (ver
    `in_reply_to` en enviar_mail). El filtrado por cliente se hace del lado
    del navegador.

    Se acota por fecha (no por cantidad): la idea es que un presupuesto
    nunca debería tardar más de una semana en contestarse, así que no hace
    falta mirar más atrás — y así no se pierde un mail real del día si ese
    día hubo mucho tráfico de mails que no son de clientes (spam, avisos).
    """
    desde = _fecha_imap(datetime.now() - timedelta(days=dias))

    def _buscar(imap):
        typ, data = imap.search(None, "SINCE", desde)
        if typ != "OK" or not data or not data[0]:
            return []
        uids = data[0].split()[-limite:]
        if not uids:
            return []
        typ, msg_data = imap.fetch(
            b",".join(uids), "(BODY.PEEK[HEADER.FIELDS (SUBJECT DATE MESSAGE-ID FROM)])"
        )
        return _parsear_headers(msg_data) if typ == "OK" else []
    return _ordenar_y_limpiar(_con_inbox(_buscar), limite)


def buscar_en_bandeja(query, limite=100):
    """Busca en TODA la bandeja de Entrada (asunto o remitente) un texto
    libre — para cuando el mail no es de un cliente reconocible entre los
    últimos recibidos (ej. casilla random de un cliente chico)."""
    query = _limpiar(query)
    if not query:
        return []

    def _buscar(imap):
        typ, data = imap.search(None, "OR", "SUBJECT", f'"{query}"', "FROM", f'"{query}"')
        if typ != "OK" or not data or not data[0]:
            return []
        uids = data[0].split()[-limite:]
        if not uids:
            return []
        typ, msg_data = imap.fetch(
            b",".join(uids), "(BODY.PEEK[HEADER.FIELDS (SUBJECT DATE MESSAGE-ID FROM)])"
        )
        return _parsear_headers(msg_data) if typ == "OK" else []
    return _ordenar_y_limpiar(_con_inbox(_buscar), limite)
