# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import os
from urllib.parse import quote

from apiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError

import frappe
from frappe import _
from frappe.integrations.google_oauth import GoogleOAuth
from frappe.utils import cint

from erpnext_sales_channels.sales_channels.export.filename import (
	catalog_upload_filename,
	should_overwrite_existing_file,
)


class GoogleDriveConnector:
	def send(self, export_doc, package):
		service = get_drive_service(export_doc)
		folder_id = ensure_folder(service, export_doc)
		overwrite = should_overwrite_existing_file(export_doc)
		filename = catalog_upload_filename(package["filename"], overwrite)
		upload_file(service, folder_id, package["path"], filename, overwrite=overwrite)

		if package.get("images_dir"):
			images_folder = ensure_child_folder(service, folder_id, "images")
			for filename in os.listdir(package["images_dir"]):
				upload_file(
					service,
					images_folder,
					os.path.join(package["images_dir"], filename),
					filename,
					overwrite=True,
				)


def get_drive_service(export_doc):
	refresh_token = export_doc.get_password("refresh_token", raise_exception=False)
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


def ensure_child_folder(service, parent_id, name):
	folder_id = find_folder(service, name, parent_id)
	if folder_id:
		return folder_id
	return create_folder(service, name, parent_id)


def find_folder(service, name, parent_id=None):
	safe_name = name.replace("\\", "\\\\").replace("'", "\\'")
	query = f"mimeType='application/vnd.google-apps.folder' and name='{safe_name}' and trashed=false"
	if parent_id:
		query += f" and '{parent_id}' in parents"
	try:
		result = service.files().list(q=query, fields="files(id,name)").execute()
	except HttpError as exc:
		frappe.throw(_("Google Drive folder lookup failed: {0}").format(exc))
	files = result.get("files") or []
	return files[0]["id"] if files else None


def create_folder(service, name, parent_id=None):
	body = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
	if parent_id:
		body["parents"] = [parent_id]
	try:
		folder = service.files().create(body=body, fields="id").execute()
	except HttpError as exc:
		frappe.throw(_("Google Drive folder creation failed: {0}").format(exc))
	return folder["id"]


def find_file(service, name, parent_id):
	safe_name = name.replace("\\", "\\\\").replace("'", "\\'")
	query = (
		f"name='{safe_name}' and '{parent_id}' in parents and trashed=false"
		" and mimeType!='application/vnd.google-apps.folder'"
	)
	try:
		result = service.files().list(q=query, fields="files(id,name)").execute()
	except HttpError as exc:
		frappe.throw(_("Google Drive file lookup failed: {0}").format(exc))
	files = result.get("files") or []
	return files[0]["id"] if files else None


def upload_file(service, parent_id, path, filename, overwrite=True):
	media = MediaFileUpload(path, resumable=True)
	try:
		if overwrite:
			existing_id = find_file(service, filename, parent_id)
			if existing_id:
				service.files().update(fileId=existing_id, media_body=media, fields="id").execute()
				return

		body = {"name": filename, "parents": [parent_id]}
		service.files().create(body=body, media_body=media, fields="id").execute()
	except HttpError as exc:
		frappe.throw(_("Google Drive upload failed: {0}").format(exc))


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
