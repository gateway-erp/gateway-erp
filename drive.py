"""
Módulo de integración con Google Drive.
- Carpetas: service account (no consumen cuota)
- Archivos PDF: OAuth del usuario (cuenta contra su cuota, no la del bot)
"""

import os
import json
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.service_account import Credentials
from google.oauth2.credentials import Credentials as UserCredentials
from google.auth.transport.requests import Request

DRIVE_ROOT_ID = os.environ.get("DRIVE_FOLDER_ID", "14UwyCzQ0CvKF6vFQHEeqfWiHbs2PoMwI")
SCOPES = ["https://www.googleapis.com/auth/drive"]


def _service():
    """Service account: para operaciones de carpeta (no consumen cuota)."""
    creds_json = os.environ.get("GOOGLE_CREDENTIALS")
    if creds_json:
        info = json.loads(creds_json)
    else:
        with open("credentials.json") as f:
            info = json.load(f)
    creds = Credentials.from_service_account_info(info, scopes=SCOPES)
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _user_service():
    """
    OAuth del usuario real: para subir archivos (cuenta contra su cuota de Drive).
    Requiere las env vars GOOGLE_USER_REFRESH_TOKEN, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET.
    Si no están configuradas, cae al service account (fallback, puede fallar por cuota).
    """
    refresh_token = os.environ.get("GOOGLE_USER_REFRESH_TOKEN")
    client_id     = os.environ.get("GOOGLE_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")

    if not refresh_token:
        print("[Drive] GOOGLE_USER_REFRESH_TOKEN no configurado, usando service account (puede fallar por cuota)")
        return _service()

    creds = UserCredentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=SCOPES,
    )
    creds.refresh(Request())
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _buscar_carpeta(service, nombre, parent_id):
    nombre_esc = nombre.replace("'", "\\'")
    q = (
        f"name='{nombre_esc}' and "
        f"'{parent_id}' in parents and "
        f"mimeType='application/vnd.google-apps.folder' and "
        f"trashed=false"
    )
    res = service.files().list(q=q, fields="files(id)").execute()
    archivos = res.get("files", [])
    return archivos[0]["id"] if archivos else None


def _crear_carpeta(service, nombre, parent_id):
    meta = {
        "name": nombre,
        "mimeType": "application/vnd.google-apps.folder",
        "parents": [parent_id],
    }
    carpeta = service.files().create(body=meta, fields="id").execute()
    return carpeta["id"]


def _obtener_o_crear(service, nombre, parent_id):
    folder_id = _buscar_carpeta(service, nombre, parent_id)
    if not folder_id:
        folder_id = _crear_carpeta(service, nombre, parent_id)
    return folder_id


def subir_presupuesto(pdf_path, nombre_archivo, codigo_cliente, nombre_cliente):
    """
    Sube el PDF a:
      Documentos/ → Clientes/ → C-XXXX - Nombre/ → Presupuestos/

    Carpetas: service account | Archivo: OAuth del usuario
    """
    # Carpetas con service account (sin cuota)
    svc_bot = _service()
    clientes_id = _obtener_o_crear(svc_bot, "Clientes", DRIVE_ROOT_ID)
    nombre_carpeta_cliente = f"C-{int(codigo_cliente):04d} - {nombre_cliente}"
    cliente_id = _obtener_o_crear(svc_bot, nombre_carpeta_cliente, clientes_id)
    presup_id  = _obtener_o_crear(svc_bot, "Presupuestos", cliente_id)

    # Subida del PDF con cuenta del usuario (tiene cuota)
    svc_user = _user_service()
    media = MediaFileUpload(pdf_path, mimetype="application/pdf", resumable=False)

    # Buscar si ya existe un archivo con el mismo nombre en la carpeta
    nombre_esc = nombre_archivo.replace("'", "\\'")
    q = f"name='{nombre_esc}' and '{presup_id}' in parents and trashed=false"
    existentes = svc_user.files().list(q=q, fields="files(id)", pageSize=5).execute().get("files", [])

    if existentes:
        # Pisa el contenido del archivo existente (mismo fileId, sin duplicado)
        file_id = existentes[0]["id"]
        svc_user.files().update(
            fileId=file_id,
            media_body=media,
        ).execute()
        # Eliminar duplicados si hubiera más de uno
        for dup in existentes[1:]:
            try:
                svc_user.files().delete(fileId=dup["id"]).execute()
            except Exception:
                pass
    else:
        archivo = svc_user.files().create(
            body={"name": nombre_archivo, "parents": [presup_id]},
            media_body=media,
            fields="id",
        ).execute()
        file_id = archivo["id"]
        svc_user.permissions().create(
            fileId=file_id,
            body={"role": "reader", "type": "anyone"},
        ).execute()

    return f"https://drive.google.com/file/d/{file_id}/view"


def mover_a_rechazados(nombre_archivo, codigo_cliente, nombre_cliente):
    """
    Mueve el PDF de Presupuestos/ a Presupuestos/Rechazados/ dentro de la carpeta del cliente.
    Retorna True si lo encontró y movió, False si no encontró el archivo.
    """
    service = _service()
    clientes_id = _buscar_carpeta(service, "Clientes", DRIVE_ROOT_ID)
    if not clientes_id:
        return False
    nombre_carpeta_cliente = f"C-{int(codigo_cliente):04d} - {nombre_cliente}"
    cliente_id = _buscar_carpeta(service, nombre_carpeta_cliente, clientes_id)
    if not cliente_id:
        return False
    presup_id = _buscar_carpeta(service, "Presupuestos", cliente_id)
    if not presup_id:
        return False

    # Buscar el archivo por nombre en Presupuestos/
    nombre_esc = nombre_archivo.replace("'", "\\'")
    q = f"name='{nombre_esc}' and '{presup_id}' in parents and trashed=false"
    res = service.files().list(q=q, fields="files(id)").execute()
    archivos = res.get("files", [])
    if not archivos:
        return False
    file_id = archivos[0]["id"]

    # Obtener o crear subcarpeta Rechazados/
    rechazados_id = _obtener_o_crear(service, "Rechazados", presup_id)

    # Mover el archivo (addParents + removeParents)
    service.files().update(
        fileId=file_id,
        addParents=rechazados_id,
        removeParents=presup_id,
        fields="id",
    ).execute()
    return True


def eliminar_presupuesto_drive(nombre_archivo, codigo_cliente, nombre_cliente):
    """
    Manda a la papelera de Drive el PDF del presupuesto (reversible — no se
    borra en forma definitiva). Busca en Presupuestos/ y en
    Presupuestos/Rechazados/ dentro de la carpeta del cliente.
    Devuelve True si encontró y papeleó al menos un archivo.
    """
    # El PDF se sube con el OAuth del usuario (ver subir_presupuesto), asi
    # que lo dueño del archivo es esa cuenta, no el service account - el
    # service account puede listar/ver pero no tiene permiso para mandarlo
    # a la papelera (403 insufficientFilePermissions). Para mandarlo a la
    # papelera hay que usar la misma cuenta que lo subió.
    service_bot  = _service()
    service_user = _user_service()
    clientes_id = _buscar_carpeta(service_bot, "Clientes", DRIVE_ROOT_ID)
    if not clientes_id:
        print("[Drive] eliminar: no encontré la carpeta 'Clientes' en la raíz")
        return False
    nombre_carpeta_cliente = f"C-{int(codigo_cliente):04d} - {nombre_cliente}"
    cliente_id = _buscar_carpeta(service_bot, nombre_carpeta_cliente, clientes_id)
    if not cliente_id:
        print(f"[Drive] eliminar: no encontré la carpeta del cliente '{nombre_carpeta_cliente}'")
        return False
    presup_id = _buscar_carpeta(service_bot, "Presupuestos", cliente_id)
    if not presup_id:
        print(f"[Drive] eliminar: '{nombre_carpeta_cliente}' no tiene carpeta 'Presupuestos'")
        return False

    carpetas = [presup_id]
    rechazados_id = _buscar_carpeta(service_bot, "Rechazados", presup_id)
    if rechazados_id:
        carpetas.append(rechazados_id)

    nombre_esc = nombre_archivo.replace("'", "\\'")
    encontrado = False
    for parent_id in carpetas:
        q = f"name='{nombre_esc}' and '{parent_id}' in parents and trashed=false"
        archivos = service_bot.files().list(q=q, fields="files(id)").execute().get("files", [])
        for a in archivos:
            service_user.files().update(fileId=a["id"], body={"trashed": True}).execute()
            encontrado = True
    if not encontrado:
        print(f"[Drive] eliminar: no encontré el archivo '{nombre_archivo}' en "
              f"'{nombre_carpeta_cliente}/Presupuestos' ni en su 'Rechazados'")
    return encontrado


def subir_documento(pdf_path, nombre_archivo, codigo_cliente, nombre_cliente, subcarpeta="Presupuestos"):
    """Sube cualquier documento a la estructura de Drive."""
    svc_bot = _service()
    clientes_id = _obtener_o_crear(svc_bot, "Clientes", DRIVE_ROOT_ID)
    nombre_carpeta_cliente = f"C-{int(codigo_cliente):04d} - {nombre_cliente}"
    cliente_id = _obtener_o_crear(svc_bot, nombre_carpeta_cliente, clientes_id)
    sub_id = _obtener_o_crear(svc_bot, subcarpeta, cliente_id)

    svc_user = _user_service()
    media = MediaFileUpload(pdf_path, mimetype="application/pdf", resumable=False)

    nombre_esc = nombre_archivo.replace("'", "\\'")
    q = f"name='{nombre_esc}' and '{sub_id}' in parents and trashed=false"
    existentes = svc_user.files().list(q=q, fields="files(id)", pageSize=5).execute().get("files", [])

    if existentes:
        file_id = existentes[0]["id"]
        svc_user.files().update(fileId=file_id, media_body=media).execute()
        for dup in existentes[1:]:
            try:
                svc_user.files().delete(fileId=dup["id"]).execute()
            except Exception:
                pass
    else:
        archivo = svc_user.files().create(
            body={"name": nombre_archivo, "parents": [sub_id]},
            media_body=media,
            fields="id",
        ).execute()
        file_id = archivo["id"]
        svc_user.permissions().create(
            fileId=file_id,
            body={"role": "reader", "type": "anyone"},
        ).execute()

    return f"https://drive.google.com/file/d/{file_id}/view"
