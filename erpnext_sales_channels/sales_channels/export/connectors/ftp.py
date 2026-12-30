# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import os
from ftplib import FTP, error_perm

import frappe
from frappe import _

from erpnext_sales_channels.sales_channels.export.filename import (
	catalog_upload_filename,
	should_overwrite_existing_file,
)


class FTPConnector:
	def send(self, export_doc, package):
		if not export_doc.ftp_host or not export_doc.ftp_user:
			frappe.throw(_("FTP host and user are required."))

		remote_path = (export_doc.ftp_path or "").strip("/")
		password = export_doc.get_password("ftp_password", raise_exception=False) or ""
		ftp = FTP()
		ftp.connect(export_doc.ftp_host, int(export_doc.ftp_port or 21))
		ftp.login(export_doc.ftp_user, password)
		if export_doc.ftp_passive:
			ftp.set_pasv(True)
		if remote_path:
			self._cwd(ftp, remote_path)

		filename = catalog_upload_filename(
			package["filename"],
			should_overwrite_existing_file(export_doc),
		)
		with open(package["path"], "rb") as handle:
			ftp.storbinary(f"STOR {filename}", handle)

		if package.get("images_dir"):
			self._cwd(ftp, "images")
			for filename in os.listdir(package["images_dir"]):
				file_path = os.path.join(package["images_dir"], filename)
				with open(file_path, "rb") as handle:
					ftp.storbinary(f"STOR {filename}", handle)
		ftp.quit()

	def _cwd(self, ftp, path):
		for part in path.split("/"):
			if not part:
				continue
			try:
				ftp.cwd(part)
			except error_perm:
				ftp.mkd(part)
				ftp.cwd(part)
