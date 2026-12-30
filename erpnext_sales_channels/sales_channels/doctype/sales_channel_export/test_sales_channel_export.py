# Copyright (c) 2026, Evgheni Nemerenco and Contributors
# See license.txt

import os
import tempfile
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_sales_channels.sales_channels.export.connectors.ftp import FTPConnector
from erpnext_sales_channels.sales_channels.export.connectors.google_drive import GoogleDriveConnector
from erpnext_sales_channels.sales_channels.export.filename import catalog_upload_filename


class TestSalesChannelExport(FrappeTestCase):
	def test_catalog_filename_keeps_original_name_when_overwriting(self):
		self.assertEqual(catalog_upload_filename("shop-catalog.json", True), "shop-catalog.json")

	def test_catalog_filename_adds_utc_timestamp_when_not_overwriting(self):
		now = datetime(2026, 12, 31, 0, 37, 15, tzinfo=timezone.utc)
		self.assertEqual(
			catalog_upload_filename("shop-catalog.json", False, now=now),
			"shop-catalog-20261231003715.json",
		)

	def test_ftp_overwrites_existing_catalog_file_by_default(self):
		stored = self._upload_ftp(overwrite=1)
		self.assertEqual(stored, ["STOR shop-catalog.json"])

	def test_ftp_creates_timestamped_catalog_file_when_overwrite_is_off(self):
		stored = self._upload_ftp(overwrite=0)
		self.assertEqual(len(stored), 1)
		self.assertRegex(stored[0], r"^STOR shop-catalog-\d{14}\.json$")

	def test_google_drive_updates_existing_catalog_file_when_overwrite_is_on(self):
		service = self._drive_service(existing_id="file-1")
		self._upload_drive(service, overwrite=1)
		service.files.return_value.update.assert_called_once()
		self.assertEqual(service.files.return_value.update.call_args.kwargs["fileId"], "file-1")
		service.files.return_value.create.assert_not_called()

	def test_google_drive_creates_timestamped_catalog_file_when_overwrite_is_off(self):
		service = self._drive_service(existing_id="file-1")
		self._upload_drive(service, overwrite=0)
		service.files.return_value.update.assert_not_called()
		service.files.return_value.create.assert_called_once()
		body = service.files.return_value.create.call_args.kwargs["body"]
		self.assertRegex(body["name"], r"^shop-catalog-\d{14}\.json$")

	def _upload_ftp(self, overwrite):
		stored = []

		class FakeFTP:
			def connect(self, host, port):
				return None

			def login(self, user, password):
				return None

			def set_pasv(self, value):
				return None

			def cwd(self, path):
				return None

			def storbinary(self, command, handle):
				stored.append(command)

			def quit(self):
				return None

		export_doc = frappe._dict(
			{
				"ftp_host": "ftp.example.com",
				"ftp_port": 21,
				"ftp_user": "user",
				"ftp_password": "",
				"ftp_path": "",
				"ftp_passive": 1,
				"overwrite_existing_file": overwrite,
			}
		)
		export_doc.get_password = lambda *args, **kwargs: ""

		with tempfile.TemporaryDirectory() as temp_dir:
			path = os.path.join(temp_dir, "shop-catalog.json")
			with open(path, "wb") as handle:
				handle.write(b"{}")
			package = {"filename": "shop-catalog.json", "path": path}

			with patch("erpnext_sales_channels.sales_channels.export.connectors.ftp.FTP", FakeFTP):
				FTPConnector().send(export_doc, package)

		return stored

	def _upload_drive(self, service, overwrite):
		export_doc = frappe._dict(
			{
				"name": "SAL-SCH-EXP-00001",
				"drive_folder_id": "folder-1",
				"overwrite_existing_file": overwrite,
			}
		)

		with tempfile.TemporaryDirectory() as temp_dir:
			path = os.path.join(temp_dir, "shop-catalog.json")
			with open(path, "wb") as handle:
				handle.write(b"{}")
			package = {"filename": "shop-catalog.json", "path": path}

			with patch(
				"erpnext_sales_channels.sales_channels.export.connectors.google_drive.get_drive_service",
				return_value=service,
			), patch(
				"erpnext_sales_channels.sales_channels.export.connectors.google_drive.MediaFileUpload",
				return_value=MagicMock(),
			):
				GoogleDriveConnector().send(export_doc, package)

	def _drive_service(self, existing_id=None):
		service = MagicMock()
		files = [{"id": existing_id, "name": "shop-catalog.json"}] if existing_id else []
		service.files.return_value.list.return_value.execute.return_value = {"files": files}
		service.files.return_value.update.return_value.execute.return_value = {"id": existing_id}
		service.files.return_value.create.return_value.execute.return_value = {"id": "new-file"}
		return service
