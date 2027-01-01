# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import os
from urllib.parse import quote

import frappe
from apiclient.http import MediaFileUpload
from frappe import _
from frappe.integrations.google_oauth import GoogleOAuth
from frappe.utils import cint
from googleapiclient.errors import HttpError

from erpnext_sales_channels.sales_channels.export.errors import ExportError, describe
from erpnext_sales_channels.sales_channels.export.filename import (
	catalog_upload_filename,
	should_overwrite_existing_file,
)
from erpnext_sales_channels.sales_channels.export.images import (
	file_fingerprint,
	images_storage_key,
	load_image_fingerprints,
	remote_image_matches,
	save_image_fingerprints,
)


class GoogleDriveConnector:
	def send(self, export_doc, package):
		service = get_drive_service(export_doc)
		folder_id = ensure_folder(service, export_doc)
		overwrite = should_overwrite_existing_file(export_doc)
		filename = catalog_upload_filename(package["filename"], overwrite)
		upload_file(service, folder_id, package["path"], filename, overwrite=overwrite)

	def upload_images(self, export_doc, folder, images_dir, on_uploaded=None):
		return upload_images(get_drive_service(export_doc), folder, images_dir, on_uploaded)


def upload_images(service, folder, images_dir, on_uploaded=None):
	"""Upload missing or changed images and return {file name: full link}."""
	ensure_link_access(service, folder)

	storage_key = images_storage_key("Google Drive", folder)
	stored = load_image_fingerprints(storage_key)
	remote_files = list_drive_files(service, folder)

	links = {}
	current = {}
	try:
		for filename in sorted(os.listdir(images_dir)):
			path = os.path.join(images_dir, filename)
			fingerprint = file_fingerprint(path)
			remote_info = remote_files.get(filename)
			if remote_image_matches(fingerprint, remote_info, stored.get(filename)):
				file_id = remote_info["id"]
			else:
				file_id = save_file(service, folder, path, filename, (remote_info or {}).get("id"))
			current[filename] = fingerprint
			links[filename] = drive_image_url(file_id)
			if on_uploaded:
				on_uploaded(filename)
	finally:
		# Keep what was uploaded even if a later image fails.
		save_image_fingerprints(storage_key, current)
	return links


def drive_image_url(file_id):
	return f"https://drive.google.com/uc?export=download&id={file_id}"


def ensure_link_access(service, folder_id):
	"""Let anyone with the link view the folder. Files in it inherit this access."""
	page_token = None
	try:
		while True:
			result = (
				service.permissions()
				.list(fileId=folder_id, fields="nextPageToken, permissions(id,type)", pageToken=page_token)
				.execute()
			)
			if any(row.get("type") == "anyone" for row in result.get("permissions") or []):
				return
			page_token = result.get("nextPageToken")
			if not page_token:
				break
		service.permissions().create(
			fileId=folder_id, body={"type": "anyone", "role": "reader"}, fields="id"
		).execute()
	except HttpError as exc:
		if exc.resp.status != 403:
			raise
		raise ExportError(
			describe(
				_("Could not open the Google Drive images folder for viewing by link."),
				[
					_("The Google account used for the export may change access to this folder."),
					_("The Google Workspace administrator allows sharing files with anyone who has the link."),
				],
				exc,
			)
		) from exc


def get_drive_service(doc, token_field="refresh_token"):
	refresh_token = doc.get_password(token_field, raise_exception=False)
	if not refresh_token:
		frappe.throw(_("Authorize Google Drive access before exporting."))

	oauth = GoogleOAuth("drive")
	token = oauth.refresh_access_token(refresh_token)
	return oauth.get_google_service_object(token.get("access_token"), refresh_token)


def ensure_folder(service, export_doc):
	if export_doc.drive_folder_id:
		return export_doc.drive_folder_id

	folder_name = export_doc.drive_folder_name or export_doc.name
	folder_id = find_folder(service, folder_name)
	if not folder_id:
		folder_id = create_folder(service, folder_name)
	frappe.db.set_value("Sales Channel Export", export_doc.name, "drive_folder_id", folder_id)
	export_doc.drive_folder_id = folder_id
	return folder_id


def find_folder(service, name, parent_id=None):
	safe_name = name.replace("\\", "\\\\").replace("'", "\\'")
	query = f"mimeType='application/vnd.google-apps.folder' and name='{safe_name}' and trashed=false"
	if parent_id:
		query += f" and '{parent_id}' in parents"
	result = service.files().list(q=query, fields="files(id,name)").execute()
	files = result.get("files") or []
	return files[0]["id"] if files else None


def create_folder(service, name, parent_id=None):
	body = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
	if parent_id:
		body["parents"] = [parent_id]
	folder = service.files().create(body=body, fields="id").execute()
	return folder["id"]


def find_file(service, name, parent_id):
	safe_name = name.replace("\\", "\\\\").replace("'", "\\'")
	query = (
		f"name='{safe_name}' and '{parent_id}' in parents and trashed=false"
		" and mimeType!='application/vnd.google-apps.folder'"
	)
	result = service.files().list(q=query, fields="files(id,name)").execute()
	files = result.get("files") or []
	return files[0]["id"] if files else None


def list_drive_files(service, parent_id):
	files = {}
	page_token = None
	query = (
		f"'{parent_id}' in parents and trashed=false"
		" and mimeType!='application/vnd.google-apps.folder'"
	)
	while True:
		result = (
			service.files()
			.list(
				q=query,
				fields="nextPageToken, files(id,name,size,md5Checksum)",
				orderBy="createdTime",
				pageToken=page_token,
				pageSize=1000,
			)
			.execute()
		)
		for row in result.get("files") or []:
			size = row.get("size")
			info = {
				"id": row["id"],
				"size": int(size) if size not in (None, "") else None,
				"md5": row.get("md5Checksum"),
			}
			# Drive allows equal names. Always take the oldest file, so links stay the same.
			files.setdefault(row["name"], info)
		page_token = result.get("nextPageToken")
		if not page_token:
			break
	return files


def upload_file(service, parent_id, path, filename, overwrite=True):
	existing_id = find_file(service, filename, parent_id) if overwrite else None
	return save_file(service, parent_id, path, filename, existing_id)


def save_file(service, parent_id, path, filename, existing_id=None):
	"""Update the existing file or create a new one, and return its ID."""
	media = MediaFileUpload(path, resumable=True)
	if existing_id:
		service.files().update(fileId=existing_id, media_body=media, fields="id").execute()
		return existing_id

	body = {"name": filename, "parents": [parent_id]}
	return service.files().create(body=body, media_body=media, fields="id").execute()["id"]


@frappe.whitelist()
def authorize_access(sales_channel_export, reauthorize=0, code=None):
	export_doc = frappe.get_doc("Sales Channel Export", sales_channel_export)
	export_doc.check_permission("write")
	oauth = GoogleOAuth("drive")
	oauth_code = code or export_doc.get_password("authorization_code", raise_exception=False)

	if not oauth_code or cint(reauthorize):
		return oauth.get_authentication_url(
			{
				"sales_channel_export": sales_channel_export,
				"redirect": f"/app/Form/{quote('Sales Channel Export')}/{quote(sales_channel_export)}",
			}
		)

	token = oauth.authorize(oauth_code)
	export_doc.authorization_code = oauth_code
	if token.get("refresh_token"):
		export_doc.refresh_token = token.get("refresh_token")
	export_doc.save()


@frappe.whitelist()
def authorize_shared_drive():
	"""Return the Google sign-in link that gives access to the shared images folder."""
	frappe.get_single("Sales Channels Settings").check_permission("write")
	nonce = frappe.generate_hash(length=32)
	frappe.cache.set_value(_shared_drive_nonce_key(), nonce, expires_in_sec=15 * 60)
	return GoogleOAuth("drive").get_authentication_url(
		{"sales_channels_settings": nonce, "redirect": "/app/sales-channels-settings"}
	)


def complete_shared_drive_authorization(nonce, code):
	# The nonce proves that this user started the sign-in, so nobody can slip in another account.
	expected = frappe.cache.get_value(_shared_drive_nonce_key(), expires=True)
	if not expected or nonce != expected:
		frappe.throw(_("The Google Drive authorization link has expired. Try again."))
	frappe.cache.delete_value(_shared_drive_nonce_key())

	settings = frappe.get_single("Sales Channels Settings")
	settings.check_permission("write")
	refresh_token = GoogleOAuth("drive").authorize(code).get("refresh_token")
	if not refresh_token:
		frappe.throw(_("Google did not grant access to Google Drive. Try again."))
	settings.shared_drive_refresh_token = refresh_token
	settings.save()


def _shared_drive_nonce_key():
	return f"sales_channels_shared_drive_oauth:{frappe.session.user}"
