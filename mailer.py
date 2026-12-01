"""Envío de mails desde la app (presupuestos).

El envío real NO es por SMTP: Render bloquea a nivel de red los puertos
salientes de SMTP (25/465/587 — confirmado con un diagnóstico, incluso
contra smtp.gmail.com), así que se usa la API HTTP de Brevo (puerto 443,
nunca bloqueado). Después, se deja además una copia en la carpeta
"Enviados" del buzón vía IMAP APPEND (puerto 993, ese sí abierto) para que
se vea igual que si el operador lo hubiera mandado a mano desde Outlook o
la webmail.

Configuración por variables de entorno (no hay nada hardcodeado a propósito):
    BREVO_API_KEY     API key de Brevo (brevo.com → Settings → SMTP & API)
    MAIL_ADDRESS      la casilla remitente (ej. administracion@gateway.com.ar;
                       tiene que estar verificada como remitente en Brevo)
    MAIL_FROM_NOMBRE  nombre que se muestra como remitente (opcional, default "Gateway")

    -- para la copia en "Enviados" (opcional; si falta, el mail se manda igual) --
    MAIL_PASSWORD     contraseña de esa casilla
    MAIL_IMAP_HOST    servidor IMAP (ej. xj000030.ferozo.com)
    MAIL_IMAP_PORT    puerto IMAP (993 = SSL)
    MAIL_SENT_FOLDER  nombre de la carpeta "Enviados" (cPanel suele usar "INBOX.Sent")
"""
import os
import time
import socket
import base64
import imaplib
import contextlib
import requests
from email.message import EmailMessage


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
        "api_key":     os.environ.get("BREVO_API_KEY", ""),
        "email":       os.environ.get("MAIL_ADDRESS", ""),
        "from_nombre": os.environ.get("MAIL_FROM_NOMBRE", "Gateway"),
        "password":    os.environ.get("MAIL_PASSWORD", ""),
        "imap_host":   os.environ.get("MAIL_IMAP_HOST", ""),
        "imap_port":   int(os.environ.get("MAIL_IMAP_PORT", "993")),
        "sent_folder": os.environ.get("MAIL_SENT_FOLDER", "INBOX.Sent"),
    }


def configurado():
    c = _config()
    return bool(c["api_key"] and c["email"])


def enviar_mail(destinatarios, asunto, cuerpo, adjunto_path=None, adjunto_nombre=None):
    """Envía un mail vía la API de Brevo y, si puede, deja una copia en
    "Enviados" por IMAP.

    Lanza RuntimeError si falta configurar BREVO_API_KEY / MAIL_ADDRESS.
    """
    cfg = _config()
    if not configurado():
        raise RuntimeError(
            "El envío de mails todavía no está configurado (faltan las variables "
            "de entorno BREVO_API_KEY / MAIL_ADDRESS)."
        )

    destinatarios = [_limpiar(d) for d in destinatarios]
    destinatarios = [d for d in destinatarios if d]

    payload = {
        "sender": {"email": cfg["email"], "name": cfg["from_nombre"]},
        "to": [{"email": d} for d in destinatarios],
        "subject": asunto,
        "textContent": cuerpo,
    }

    adjunto_bytes = None
    if adjunto_path:
        with open(adjunto_path, "rb") as f:
            adjunto_bytes = f.read()
        payload["attachment"] = [{
            "content": base64.b64encode(adjunto_bytes).decode("ascii"),
            "name": adjunto_nombre or os.path.basename(adjunto_path),
        }]

    resp = requests.post(
        "https://api.brevo.com/v3/smtp/email",
        headers={"api-key": cfg["api_key"], "Content-Type": "application/json", "Accept": "application/json"},
        json=payload,
        timeout=20,
    )
    if resp.status_code >= 300:
        raise RuntimeError(f"Brevo rechazó el envío ({resp.status_code}): {resp.text}")

    # Copia en "Enviados" — opcional, solo si hay credenciales IMAP cargadas.
    if cfg["password"] and cfg["imap_host"]:
        try:
            msg = EmailMessage()
            msg["From"]    = cfg["email"]
            msg["To"]      = ", ".join(destinatarios)
            msg["Subject"] = asunto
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
