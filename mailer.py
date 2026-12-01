"""Envío de mails desde la app (presupuestos) por SMTP, con copia en la carpeta
"Enviados" del buzón vía IMAP APPEND — para que quede visible en Outlook/webmail
igual que si el operador lo hubiera mandado a mano.

Configuración por variables de entorno (no hay nada hardcodeado a propósito):
    MAIL_ADDRESS      la casilla que envía (ej. operador@gateway.com.ar)
    MAIL_PASSWORD     su contraseña
    MAIL_SMTP_HOST    servidor SMTP (ej. mail.gateway.com.ar)
    MAIL_SMTP_PORT    puerto SMTP (465 = SSL directo, 587 = STARTTLS)
    MAIL_IMAP_HOST    servidor IMAP (ej. mail.gateway.com.ar)
    MAIL_IMAP_PORT    puerto IMAP (993 = SSL)
    MAIL_SENT_FOLDER  nombre de la carpeta "Enviados" (cPanel suele usar "INBOX.Sent")
"""
import os
import time
import socket
import smtplib
import imaplib
import contextlib
from email.message import EmailMessage


@contextlib.contextmanager
def _solo_ipv4():
    """Fuerza resolución IPv4. El contenedor de Render no tiene salida por
    IPv6 y el host de Ferozo publica un registro AAAA — sin este parche la
    conexión falla con 'Network is unreachable' al intentar la ruta IPv6
    antes de llegar a probar IPv4. El hostname original se sigue usando para
    la verificación del certificado TLS, solo se filtra la familia de red."""
    original = socket.getaddrinfo
    def solo_ipv4(host, port, family=0, type=0, proto=0, flags=0):
        return original(host, port, socket.AF_INET, type, proto, flags)
    socket.getaddrinfo = solo_ipv4
    try:
        yield
    finally:
        socket.getaddrinfo = original


def _config():
    return {
        "email":       os.environ.get("MAIL_ADDRESS", ""),
        "password":    os.environ.get("MAIL_PASSWORD", ""),
        "smtp_host":   os.environ.get("MAIL_SMTP_HOST", ""),
        "smtp_port":   int(os.environ.get("MAIL_SMTP_PORT", "465")),
        "imap_host":   os.environ.get("MAIL_IMAP_HOST", ""),
        "imap_port":   int(os.environ.get("MAIL_IMAP_PORT", "993")),
        "sent_folder": os.environ.get("MAIL_SENT_FOLDER", "INBOX.Sent"),
    }


def configurado():
    c = _config()
    return bool(c["email"] and c["password"] and c["smtp_host"])


def enviar_mail(destinatarios, asunto, cuerpo, adjunto_path=None, adjunto_nombre=None):
    """Envía un mail por SMTP y, si puede, deja una copia en "Enviados" por IMAP.

    Lanza RuntimeError si falta configurar las variables MAIL_*.
    """
    cfg = _config()
    if not configurado():
        raise RuntimeError(
            "El envío de mails todavía no está configurado (faltan las variables "
            "de entorno MAIL_ADDRESS / MAIL_PASSWORD / MAIL_SMTP_HOST)."
        )

    destinatarios = [d.strip().strip("'\"“”‘’").strip() for d in destinatarios]
    destinatarios = [d for d in destinatarios if d]

    msg = EmailMessage()
    msg["From"]    = cfg["email"]
    msg["To"]      = ", ".join(destinatarios)
    msg["Subject"] = asunto
    msg.set_content(cuerpo)

    if adjunto_path:
        with open(adjunto_path, "rb") as f:
            msg.add_attachment(
                f.read(), maintype="application", subtype="pdf",
                filename=adjunto_nombre or os.path.basename(adjunto_path),
            )

    with _solo_ipv4():
        # Puerto 465 = SSL directo (smtps); cualquier otro (ej. 587) = STARTTLS.
        if cfg["smtp_port"] == 465:
            with smtplib.SMTP_SSL(cfg["smtp_host"], cfg["smtp_port"], timeout=20) as s:
                s.login(cfg["email"], cfg["password"])
                s.send_message(msg)
        else:
            with smtplib.SMTP(cfg["smtp_host"], cfg["smtp_port"], timeout=20) as s:
                s.starttls()
                s.login(cfg["email"], cfg["password"])
                s.send_message(msg)

        try:
            with imaplib.IMAP4_SSL(cfg["imap_host"], cfg["imap_port"]) as imap:
                imap.login(cfg["email"], cfg["password"])
                imap.append(
                    cfg["sent_folder"], "\\Seen",
                    imaplib.Time2Internaldate(time.time()), msg.as_bytes(),
                )
        except Exception as e:
            # El mail ya salió — que no se haya podido guardar la copia en
            # Enviados no debería reportarse como un error de envío.
            print(f"[mailer] No se pudo guardar copia en '{cfg['sent_folder']}': {e}")

    return True
