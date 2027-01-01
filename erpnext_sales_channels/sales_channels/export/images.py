# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import hashlib
import json
import os
import re
from urllib.parse import parse_qs, urlparse

import frappe
from frappe import _
from frappe.utils import cint
from frappe.utils.synchronization import filelock

IMAGE_EXPORT_METHODS = {"FTP", "Google Drive"}


EMAIL_SHARED_DRIVE = "Shared Google Drive Folder"


def images_storage(export_doc):
	"""Return where the export uploads images: "FTP", "Google Drive", or None."""
	if export_doc.export_method == "Email":
		return "Google Drive" if export_doc.get("email_images") == EMAIL_SHARED_DRIVE else None
	if cint(export_doc.get("include_images")) and export_doc.export_method in IMAGE_EXPORT_METHODS:
		return export_doc.export_method
	return None


@frappe.whitelist()
def is_shared_drive_configured():
	"""Email exports have no Google access of their own, so they need both the folder and the access."""
	settings = frappe.get_single("Sales Channels Settings")
	return bool(
		(settings.shared_images_drive_folder or "").strip()
		and settings.get_password("shared_drive_refresh_token", raise_exception=False)
	)


def resolve_catalog_folder(export_doc):
	"""Return the Google Drive folder ID for the catalog file, or None for other export methods."""
	if export_doc.export_method != "Google Drive":
		return None
	folder = drive_folder_id(export_doc.get("drive_folder_id"), _("Google Drive Folder"))
	if not folder:
		frappe.throw(_("Set the Google Drive folder for the catalog file in this export."))
	return folder


def resolve_images_folder(export_doc):
	"""Return the FTP path or Google Drive folder ID for images, or None if images are not uploaded."""
	storage = images_storage(export_doc)
	if not storage:
		return None

	if export_doc.export_method == "Email":
		if not is_shared_drive_configured():
			frappe.throw(
				_(
					"Set the Google Drive images folder and authorize access in {0}, or choose ERPNext File Link."
				).format(settings_link())
			)
		return drive_folder_id(
			frappe.db.get_single_value("Sales Channels Settings", "shared_images_drive_folder")
		)

	is_ftp = storage == "FTP"
	shared = cint(export_doc.get("use_shared_images_folder"))
	if shared:
		fieldname = "shared_images_ftp_path" if is_ftp else "shared_images_drive_folder"
		value = frappe.db.get_single_value("Sales Channels Settings", fieldname)
	else:
		value = export_doc.get("images_ftp_path" if is_ftp else "images_drive_folder")

	folder = normalize_ftp_path(value) if is_ftp else drive_folder_id(value)
	if folder:
		return folder

	if shared:
		frappe.throw(
			_(
				"Set the shared images folder for {0} in {1}, or turn off Use Shared Images Folder."
			).format(export_doc.export_method, settings_link())
		)
	frappe.throw(_("Set the images folder for this export, or turn on Use Shared Images Folder."))


def settings_link():
	return f"<a href='/app/sales-channels-settings'>{_('Sales Channels Settings')}</a>"


def normalize_ftp_path(value):
	return "/".join(part.strip() for part in (value or "").split("/") if part.strip())


def drive_folder_id(value, label=None):
	"""Get the folder ID from a link or ID. label is the field name for the error message."""
	value = (value or "").strip()
	if not value:
		return ""

	folder_id = value
	if "/" in value:
		url = urlparse(value)
		match = re.search(r"/folders/([^/]+)", url.path)
		folder_id = match.group(1) if match else (parse_qs(url.query).get("id") or [""])[0]

	if not re.fullmatch(r"[A-Za-z0-9_-]+", folder_id):
		frappe.throw(_("{0} must be a folder link or ID.").format(label or _("Google Drive Images Folder")))
	return folder_id


def file_fingerprint(path):
	digest = hashlib.md5()
	with open(path, "rb") as handle:
		for chunk in iter(lambda: handle.read(1024 * 1024), b""):
			digest.update(chunk)
	return {"md5": digest.hexdigest(), "size": os.path.getsize(path)}


def remote_image_matches(local_fp, remote_info, stored_fp=None):
	if not local_fp or not remote_info:
		return False

	remote_size = remote_info.get("size")
	if remote_size is not None and int(remote_size) != int(local_fp["size"]):
		return False

	remote_md5 = (remote_info.get("md5") or "").lower()
	if remote_md5:
		return remote_md5 == local_fp["md5"]

	stored_md5 = ((stored_fp or {}).get("md5") or "").lower()
	return bool(stored_md5) and stored_md5 == local_fp["md5"]


def images_storage_key(*location):
	"""Identify a remote folder, so that every export that writes to it shares one record."""
	return hashlib.sha256(json.dumps([str(part) for part in location]).encode()).hexdigest()[:32]


def load_image_fingerprints(storage_key):
	path = fingerprint_file(storage_key)
	if not os.path.exists(path):
		return {}
	try:
		with open(path, encoding="utf-8") as handle:
			data = json.load(handle)
	except (OSError, ValueError):
		return {}
	return data if isinstance(data, dict) else {}


def save_image_fingerprints(storage_key, fingerprints):
	"""Merge into the saved record: each export knows only about its own part of the folder."""
	if not fingerprints:
		return

	path = fingerprint_file(storage_key)
	os.makedirs(os.path.dirname(path), exist_ok=True)
	with filelock(f"sales_channel_images_{storage_key}"):
		merged = {**load_image_fingerprints(storage_key), **fingerprints}
		temp_path = f"{path}.tmp"
		with open(temp_path, "w", encoding="utf-8") as handle:
			json.dump(merged, handle, ensure_ascii=False, indent=2, sort_keys=True)
		os.replace(temp_path, path)


def fingerprint_file(storage_key):
	return frappe.get_site_path("private", "files", "sales_channel_export", f"{storage_key}-images.json")
