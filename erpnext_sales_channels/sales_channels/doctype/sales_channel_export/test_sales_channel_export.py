# Copyright (c) 2026, Evgheni Nemerenco and Contributors
# See license.txt

import hashlib
import json
import os
import shutil
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from ftplib import error_perm, error_temp
from smtplib import SMTPRecipientsRefused
from socket import gaierror
from unittest.mock import MagicMock, patch

import frappe
from frappe.integrations.google_oauth import GoogleAuthenticationError
from frappe.tests.utils import FrappeTestCase
from frappe.utils.password import remove_encrypted_password, set_encrypted_password
from googleapiclient.errors import HttpError
from httplib2 import Response

from erpnext_sales_channels.patches import set_images_folder
from erpnext_sales_channels.sales_channels.export import google_callback, runner
from erpnext_sales_channels.sales_channels.export.connectors import google_drive
from erpnext_sales_channels.sales_channels.export.connectors.ftp import FTPConnector, ftp_image_url
from erpnext_sales_channels.sales_channels.export.connectors.google_drive import (
	GoogleDriveConnector,
	ensure_link_access,
)
from erpnext_sales_channels.sales_channels.export.errors import ExportError, explain_error, skip_advice
from erpnext_sales_channels.sales_channels.export.filename import catalog_upload_filename
from erpnext_sales_channels.sales_channels.export.images import (
	drive_folder_id,
	remote_image_matches,
	resolve_catalog_folder,
	resolve_images_folder,
)
from erpnext_sales_channels.sales_channels.export.progress import ExportProgress

EXPORT = "erpnext_sales_channels.sales_channels.export"


class FakeFTPServer:
	"""Keeps files by full path, so several exports can use the same server."""

	def __init__(self, support_hash=False, support_mlsd=True):
		self.files = {}
		self.stored = []
		self.hashed = []
		self.support_hash = support_hash
		self.support_mlsd = support_mlsd

	def connect_client(self):
		return FakeFTP(self)


class FakeFTP:
	def __init__(self, server):
		self.server = server
		self.path = ""
		self.binary = False

	def connect(self, host, port, timeout=None):
		return None

	def login(self, user, password):
		return None

	def set_pasv(self, value):
		return None

	def cwd(self, path):
		self.path = f"{self.path}{path}/"

	def mkd(self, path):
		return None

	def voidcmd(self, command):
		self.binary = command == "TYPE I"

	def _names(self):
		return [
			path[len(self.path) :]
			for path in self.server.files
			if path.startswith(self.path) and "/" not in path[len(self.path) :]
		]

	def mlsd(self):
		if not self.server.support_mlsd:
			raise error_perm("500 Unknown command")
		self.binary = False
		return [
			(name, {"type": "file", "size": str(len(self.server.files[self.path + name]))})
			for name in self._names()
		]

	def nlst(self):
		self.binary = False
		return self._names()

	def size(self, name):
		if not self.binary:
			raise error_perm("550 SIZE not allowed in ASCII mode")
		return len(self.server.files[self.path + name])

	def sendcmd(self, command):
		if command == "FEAT":
			return "211-Features\n XMD5\n211 End" if self.server.support_hash else "211-Features\n211 End"
		name = command.split(" ", 1)[1]
		self.server.hashed.append(name)
		return f"250 {hashlib.md5(self.server.files[self.path + name]).hexdigest()}"

	def storbinary(self, command, handle):
		path = self.path + command.split(" ", 1)[1]
		self.server.stored.append(path)
		self.server.files[path] = handle.read()

	def quit(self):
		return None


class TestSalesChannelExport(FrappeTestCase):
	def setUp(self):
		super().setUp()
		self.temp_dir = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, self.temp_dir, ignore_errors=True)
		fingerprints = patch(
			f"{EXPORT}.images.fingerprint_file",
			side_effect=lambda key: os.path.join(self.temp_dir, "fingerprints", f"{key}.json"),
		)
		fingerprints.start()
		self.addCleanup(fingerprints.stop)

	def test_catalog_filename_keeps_original_name_when_overwriting(self):
		self.assertEqual(catalog_upload_filename("shop-catalog.json", True), "shop-catalog.json")

	def test_catalog_filename_adds_utc_timestamp_when_not_overwriting(self):
		now = datetime(2026, 12, 31, 0, 37, 15, tzinfo=timezone.utc)
		self.assertEqual(
			catalog_upload_filename("shop-catalog.json", False, now=now),
			"shop-catalog-20261231003715.json",
		)

	def test_ftp_overwrites_existing_catalog_file_by_default(self):
		self.assertEqual(self._send_ftp(overwrite=1), ["exports/shop-catalog.json"])

	def test_ftp_creates_timestamped_catalog_file_when_overwrite_is_off(self):
		stored = self._send_ftp(overwrite=0)
		self.assertEqual(len(stored), 1)
		self.assertRegex(stored[0], r"^exports/shop-catalog-\d{14}\.json$")

	def test_google_drive_updates_existing_catalog_file_when_overwrite_is_on(self):
		service = self._drive_service([{"id": "file-1", "name": "shop-catalog.json"}])
		self._send_drive(service, overwrite=1)
		service.files.return_value.update.assert_called_once()
		self.assertEqual(service.files.return_value.update.call_args.kwargs["fileId"], "file-1")
		service.files.return_value.create.assert_not_called()

	def test_google_drive_creates_timestamped_catalog_file_when_overwrite_is_off(self):
		service = self._drive_service([{"id": "file-1", "name": "shop-catalog.json"}])
		self._send_drive(service, overwrite=0)
		service.files.return_value.update.assert_not_called()
		service.files.return_value.create.assert_called_once()
		body = service.files.return_value.create.call_args.kwargs["body"]
		self.assertRegex(body["name"], r"^shop-catalog-\d{14}\.json$")

	def test_remote_image_matches_only_when_content_is_the_same(self):
		local = {"md5": "abc", "size": 10}
		self.assertFalse(remote_image_matches(local, None))
		self.assertFalse(remote_image_matches(local, {"size": 11, "md5": "abc"}))
		self.assertTrue(remote_image_matches(local, {"size": 10, "md5": "abc"}))
		self.assertFalse(remote_image_matches(local, {"size": 10}, {"md5": "zzz"}))
		self.assertTrue(remote_image_matches(local, {"size": 10}, {"md5": "abc"}))
		self.assertFalse(remote_image_matches(local, {"size": 10}))

	def test_ftp_uploads_only_missing_or_changed_images(self):
		for support_mlsd in (True, False):
			with self.subTest(support_mlsd=support_mlsd):
				server = FakeFTPServer(support_mlsd=support_mlsd)
				folder = f"shared/{support_mlsd}"
				images = {"a.jpg": b"one", "b.jpg": b"two"}
				self.assertEqual(self._upload_ftp(server, images, folder), ["a.jpg", "b.jpg"])
				self.assertEqual(self._upload_ftp(server, images, folder), [])

				images = {"a.jpg": b"ONE", "b.jpg": b"two", "c.jpg": b"three"}
				self.assertEqual(self._upload_ftp(server, images, folder), ["a.jpg", "c.jpg"])

				del server.files[f"{folder}/b.jpg"]
				self.assertEqual(self._upload_ftp(server, images, folder), ["b.jpg"])

	def test_ftp_second_channel_keeps_the_record_of_the_first(self):
		server = FakeFTPServer()
		self.assertEqual(self._upload_ftp(server, {"a.jpg": b"one", "b.jpg": b"two"}), ["a.jpg", "b.jpg"])
		self.assertEqual(self._upload_ftp(server, {"b.jpg": b"two", "c.jpg": b"three"}), ["c.jpg"])
		self.assertEqual(self._upload_ftp(server, {"a.jpg": b"one", "b.jpg": b"two"}), [])

	def test_ftp_asks_for_hashes_of_own_images_only(self):
		server = FakeFTPServer(support_hash=True)
		server.files = {
			"shared/images/a.jpg": b"same",
			"shared/images/b.jpg": b"old-size",
			"shared/images/other.jpg": b"other",
		}
		uploaded = self._upload_ftp(server, {"a.jpg": b"same", "b.jpg": b"new", "c.jpg": b"missing"})
		self.assertEqual(uploaded, ["b.jpg", "c.jpg"])
		self.assertEqual(server.hashed, ["a.jpg"])

	def test_ftp_link_is_full_and_has_no_credentials(self):
		export_doc = self._ftp_export(ftp_password="secret")
		self.assertEqual(
			ftp_image_url(export_doc, "shared/images", "INV00077.jpg"),
			"ftp://ftp.example.com/shared/images/INV00077.jpg",
		)
		export_doc.ftp_port = 2121
		self.assertEqual(
			ftp_image_url(export_doc, "общая", "my photo#1.jpg"),
			"ftp://ftp.example.com:2121/%D0%BE%D0%B1%D1%89%D0%B0%D1%8F/my%20photo%231.jpg",
		)

	def test_google_drive_uploads_only_missing_or_changed_images(self):
		service = self._drive_service(
			[
				self._drive_image("img-1", "a.jpg", b"cover"),
				self._drive_image("img-2", "b.jpg", b"old-photo"),
				self._drive_image("img-duplicate", "a.jpg", b"duplicate"),
			]
		)
		images_dir = self._write_images({"a.jpg": b"cover", "b.jpg": b"new-photo", "c.jpg": b"extra"})
		with self._patch_drive(service):
			links = GoogleDriveConnector().upload_images(
				frappe._dict(name="EXP-1"), "images-folder", images_dir
			)

		updated = [call.kwargs["fileId"] for call in service.files.return_value.update.call_args_list]
		created = [call.kwargs["body"] for call in service.files.return_value.create.call_args_list]
		self.assertEqual(updated, ["img-2"])
		self.assertEqual(created, [{"name": "c.jpg", "parents": ["images-folder"]}])
		url = "https://drive.google.com/uc?export=download&id="
		self.assertEqual(links, {"a.jpg": f"{url}img-1", "b.jpg": f"{url}img-2", "c.jpg": f"{url}new-file"})

	def test_google_drive_opens_folder_by_link_once(self):
		service = self._drive_service([])
		permissions = service.permissions.return_value
		permissions.list.return_value.execute.return_value = {"permissions": [{"id": "1", "type": "user"}]}
		ensure_link_access(service, "images-folder")
		permissions.create.assert_called_once_with(
			fileId="images-folder", body={"type": "anyone", "role": "reader"}, fields="id"
		)

		permissions.create.reset_mock()
		permissions.list.return_value.execute.return_value = {"permissions": [{"id": "2", "type": "anyone"}]}
		ensure_link_access(service, "images-folder")
		permissions.create.assert_not_called()

	def test_drive_folder_accepts_link_or_id(self):
		for value in (
			"1AbC_d-E",
			" 1AbC_d-E ",
			"https://drive.google.com/drive/folders/1AbC_d-E?usp=sharing",
			"https://drive.google.com/drive/u/0/folders/1AbC_d-E",
			"https://drive.google.com/open?id=1AbC_d-E",
		):
			self.assertEqual(drive_folder_id(value), "1AbC_d-E")
		self.assertEqual(drive_folder_id(None), "")
		for value in ("my folder", "https://drive.google.com/drive/my-drive"):
			self.assertRaises(frappe.ValidationError, drive_folder_id, value)

	def test_catalog_folder_accepts_link_and_is_required(self):
		link = "https://drive.google.com/drive/folders/1AbC_d-E?usp=sharing"
		export_doc = frappe._dict(export_method="Google Drive", drive_folder_id=link)
		self.assertEqual(resolve_catalog_folder(export_doc), "1AbC_d-E")
		for value in (None, " ", "My folder"):
			export_doc.drive_folder_id = value
			self.assertRaises(frappe.ValidationError, resolve_catalog_folder, export_doc)
		self.assertIsNone(resolve_catalog_folder(frappe._dict(export_method="FTP")))

	def test_images_folder_comes_from_settings_or_export(self):
		self._set_shared_folders("/shared/images/", "shared-id")
		self.assertEqual(resolve_images_folder(self._image_export("FTP", shared=1)), "shared/images")
		self.assertEqual(resolve_images_folder(self._image_export("Google Drive", shared=1)), "shared-id")

		own = {"images_ftp_path": "/own", "images_drive_folder": "own-id"}
		self.assertEqual(resolve_images_folder(self._image_export("FTP", shared=0, **own)), "own")
		self.assertEqual(resolve_images_folder(self._image_export("Google Drive", shared=0, **own)), "own-id")

	def test_images_folder_is_required_when_images_are_included(self):
		self._set_shared_folders("", "")
		for method in ("FTP", "Google Drive"):
			for shared in (1, 0):
				with self.subTest(method=method, shared=shared):
					export_doc = self._image_export(method, shared=shared)
					self.assertRaises(frappe.ValidationError, resolve_images_folder, export_doc)
					export_doc.include_images = 0
					self.assertIsNone(resolve_images_folder(export_doc))
		self.assertIsNone(resolve_images_folder(self._image_export("Email", shared=1)))

		doc = frappe.new_doc("Sales Channel Export")
		doc.update({"export_method": "FTP", "schedule": "Manual", "include_images": 1})
		self.assertEqual(doc.use_shared_images_folder, 1)
		self.assertRaises(frappe.ValidationError, doc.validate)
		self._set_shared_folders("shared", "")
		doc.validate()

	def test_channels_share_images_and_keep_their_own_order(self):
		self._set_shared_folders("shared/images", "")
		server = FakeFTPServer()
		files = {"a.jpg": b"one", "b.jpg": b"two"}
		url = "https://erp.example.com/files/"

		first = self._run_export(server, "first", [f"{url}a.jpg", f"{url}b.jpg"], files)
		second = self._run_export(server, "second", [f"{url}b.jpg", f"{url}a.jpg"], files)

		link = "ftp://ftp.example.com/shared/images/"
		self.assertEqual(first, [f"{link}a.jpg", f"{link}b.jpg"])
		self.assertEqual(second, [f"{link}b.jpg", f"{link}a.jpg"])
		self.assertEqual(
			server.stored,
			[
				"shared/images/a.jpg",
				"shared/images/b.jpg",
				"exports/first-catalog.json",
				"exports/second-catalog.json",
			],
		)

	def test_email_uses_shared_drive_only_when_it_is_configured(self):
		drive = frappe._dict(export_method="Email", email_images="Shared Google Drive Folder")
		self.assertIsNone(resolve_images_folder(frappe._dict(export_method="Email")))
		self.assertIsNone(
			resolve_images_folder(frappe._dict(export_method="Email", email_images="ERPNext File Link"))
		)

		for folder, token in (("", None), ("shared-id", None), ("", "token")):
			with self.subTest(folder=folder, token=token):
				self._set_shared_folders("shared", folder)
				self._set_shared_drive_token(token)
				self.assertRaises(frappe.ValidationError, resolve_images_folder, drive)

		self._set_shared_folders("", "shared-id")
		self._set_shared_drive_token("token")
		self.assertEqual(resolve_images_folder(drive), "shared-id")

	def test_email_catalog_links_to_chosen_images(self):
		self._set_shared_folders("", "shared-id")
		self._set_shared_drive_token("token")
		url = "https://erp.example.com/files/a.jpg"

		service = self._drive_service([])
		links, get_service = self._run_email_export(service, "ERPNext File Link", url)
		self.assertEqual(links, [url])
		get_service.assert_not_called()

		links, get_service = self._run_email_export(service, "Shared Google Drive Folder", url)
		self.assertEqual(links, ["https://drive.google.com/uc?export=download&id=new-file"])
		doc, token_field = get_service.call_args.args
		self.assertEqual(
			(doc.doctype, token_field), ("Sales Channels Settings", "shared_drive_refresh_token")
		)
		body = service.files.return_value.create.call_args.kwargs["body"]
		self.assertEqual(body, {"name": "a.jpg", "parents": ["shared-id"]})

	def test_shared_drive_authorization_saves_token_once(self):
		oauth = MagicMock()
		oauth.return_value.get_authentication_url.side_effect = lambda state: state
		oauth.return_value.authorize.return_value = {"refresh_token": "new-token"}
		self._set_shared_drive_token(None)
		with (
			patch(f"{EXPORT}.connectors.google_drive.GoogleOAuth", oauth),
			patch.object(google_callback.frappe.db, "commit"),
		):
			state = google_drive.authorize_shared_drive()
			forged = json.dumps({**state, "sales_channels_settings": "forged"})
			self.assertRaises(frappe.ValidationError, google_callback.callback, forged, "code")
			oauth.return_value.authorize.assert_not_called()

			google_callback.callback(json.dumps(state), "code")
			settings = frappe.get_single("Sales Channels Settings")
			self.assertEqual(settings.get_password("shared_drive_refresh_token"), "new-token")
			self.assertEqual(frappe.local.response["location"], "/app/sales-channels-settings")
			self.assertRaises(frappe.ValidationError, google_callback.callback, json.dumps(state), "code")

	def test_catalog_never_links_to_missing_image_files(self):
		self._set_shared_folders("shared/images", "")
		server = FakeFTPServer()
		url = "https://erp.example.com/files/"
		links = self._run_export(server, "first", [f"{url}lost.jpg", f"{url}a.jpg"], {"a.jpg": b"one"})
		self.assertEqual(links, ["ftp://ftp.example.com/shared/images/a.jpg"])
		self.assertNotIn(b"erp.example.com", server.files["exports/first-catalog.json"])

	def test_items_without_image_files_are_skipped_and_reported(self):
		catalog = {
			"items": [
				{"item_code": "ITEM-1", "images": ["/files/a.jpg", "/files/lost.jpg"]},
				{"item_code": "ITEM-2", "images": ["/files/lost.jpg"]},
			],
			"skipped": [],
		}
		source_dir = self._write_images({"a.jpg": b"one"})
		with patch.object(
			runner,
			"local_file_path",
			side_effect=lambda url: os.path.join(source_dir, os.path.basename(url)),
		):
			runner.drop_missing_images(catalog)

		self.assertEqual(catalog["items"], [{"item_code": "ITEM-1", "images": ["/files/a.jpg"]}])
		self.assertEqual(catalog["skipped"], [{"item_code": "ITEM-2", "reason": "Image files are missing"}])
		self.assertEqual(
			runner.missing_images_report(catalog),
			"Photos left out, file is missing: 1\nITEM-1: /files/lost.jpg",
		)

	def test_export_fails_when_shared_folder_was_cleared(self):
		self._set_shared_folders("", "")
		server = FakeFTPServer()
		with self.assertRaises(frappe.ValidationError):
			self._run_export(server, "first", ["/files/a.jpg"], {"a.jpg": b"one"})
		self.assertEqual(server.stored, [])

	def test_local_file_path_keeps_special_characters(self):
		path = runner.local_file_path("https://erp.example.com/files/photo #1.jpg")
		self.assertEqual(os.path.basename(path), "photo #1.jpg")
		self.assertIsNone(runner.local_file_path("https://example.com/photo.jpg"))

	def test_patch_keeps_current_images_folder(self):
		rows = {
			"TEST-EXP-FTP": {"export_method": "FTP", "include_images": 1, "ftp_path": "/shop/"},
			"TEST-EXP-FTP-ROOT": {"export_method": "FTP", "include_images": 1},
			"TEST-EXP-DRIVE": {"export_method": "Google Drive", "include_images": 1},
			"TEST-EXP-PLAIN": {"export_method": "FTP", "include_images": 0},
		}
		for name, values in rows.items():
			doc = frappe.new_doc("Sales Channel Export")
			doc.update({"name": name, **values})
			doc.db_insert()

		set_images_folder.execute()

		def saved(name):
			return frappe.db.get_value(
				"Sales Channel Export", name, ["use_shared_images_folder", "images_ftp_path"]
			)

		self.assertEqual(saved("TEST-EXP-FTP"), (0, "shop/images"))
		self.assertEqual(saved("TEST-EXP-FTP-ROOT"), (0, "images"))
		self.assertEqual(saved("TEST-EXP-DRIVE"), (0, None))
		self.assertEqual(saved("TEST-EXP-PLAIN"), (1, None))

	def test_export_reports_processed_items_and_exported_files(self):
		self._set_shared_folders("shared/images", "")
		state = {}
		files = {"a.jpg": b"one", "b.jpg": b"two"}
		images = ["/files/a.jpg", "/files/b.jpg"]
		self._run_export(FakeFTPServer(), "first", images, files, lambda **values: state.update(values))
		self.assertEqual(
			state, {"stage": "sent", "images_total": 2, "images_exported": 2, "data_files_exported": 1}
		)

	def test_upload_reports_unchanged_images_too(self):
		server = FakeFTPServer()
		images = {"a.jpg": b"one", "b.jpg": b"two"}
		self._upload_ftp(server, images)
		server.stored.clear()
		ready = []
		with patch(f"{EXPORT}.connectors.ftp.FTP", server.connect_client):
			FTPConnector().upload_images(
				self._ftp_export(), "shared/images", self._write_images(images), ready.append
			)
		self.assertEqual(server.stored, [])
		self.assertEqual(ready, ["a.jpg", "b.jpg"])

	def test_errors_explain_the_problem_and_what_to_check(self):
		google = self._image_export("Google Drive", shared=1)
		email = frappe._dict(export_method="Email")
		cases = [
			(ConnectionRefusedError(111, "Connection refused"), "FTP", "the connection was refused"),
			(gaierror(-2, "Name or service not known"), "FTP", "was not found"),
			(TimeoutError("timed out"), "FTP", "did not respond in time"),
			(EOFError(), "FTP", "was lost"),
			(error_perm("530 Login incorrect."), "FTP", "user name or password"),
			(error_perm("530 Non-anonymous sessions must use encryption."), "FTP", "FTPS"),
			(error_perm("550 Permission denied"), "FTP", "did not allow opening the folder"),
			(error_perm("552 Quota exceeded"), "FTP", "not enough space"),
			(error_temp("425 Cannot open data connection"), "FTP", "file transfer"),
			(OSError(28, "No space left on device"), "FTP", "ERPNext server could not read or write"),
			(GoogleAuthenticationError("Refresh Error"), "Google Drive", "no longer accepts"),
			(self._http_error(404, "notFound"), "Google Drive", "folder was not found"),
			(self._http_error(403, "storageQuotaExceeded"), "Google Drive", "no free space"),
			(self._http_error(403, "userRateLimitExceeded"), "Google Drive", "limited the number"),
			(self._http_error(403, "forbidden"), "Google Drive", "did not allow access"),
			(self._http_error(503, "backendError"), "Google Drive", "temporarily unavailable"),
			(ConnectionResetError(104, "reset"), "Google Drive", "Could not connect to Google Drive"),
			(SMTPRecipientsRefused({"x": (550, b"no")}), "Email", "recipient address"),
			(frappe.OutgoingEmailError("no account"), "Email", "outgoing mail is not set up"),
			(KeyError("x"), None, "unexpected error"),
		]
		docs = {"FTP": self._ftp_export(), "Google Drive": google, "Email": email}
		for exc, service, expected in cases:
			with self.subTest(error=repr(exc), service=service):
				text = explain_error(exc, docs.get(service), service)
				self.assertIn(expected, text.split("\n")[0])
				self.assertIn("What to check:\n• ", text)
				self.assertIn("Technical details: ", text)

		self.assertEqual(
			explain_error(frappe.ValidationError("Set the folder"), google, "FTP"), "Set the folder"
		)

	def test_email_connection_error_from_frappe_is_explained(self):
		try:
			try:
				raise ConnectionRefusedError(111, "Connection refused")
			except OSError as exc:
				frappe.throw(f"Invalid Outgoing Mail Server or Port: {exc}")
		except frappe.ValidationError as exc:
			text = explain_error(exc, frappe._dict(export_method="Email"), "Email")
		self.assertTrue(text.startswith("Could not connect to the mail server."))

	def test_failed_export_raises_explained_error(self):
		self._set_shared_folders("shared/images", "")
		server = FakeFTPServer()
		with patch.object(FakeFTP, "login", side_effect=error_perm("530 Login incorrect.")):
			with self.assertRaisesRegex(ExportError, "ftp.example.com:21 did not accept the user name"):
				self._run_export(server, "first", ["/files/a.jpg"], {"a.jpg": b"one"})

	def test_skip_advice_covers_each_reason_once(self):
		reasons = ("No export images", "No export images", "Missing translation: ro")
		text = skip_advice([{"item_code": "A", "reason": reason} for reason in reasons])
		self.assertEqual(text.count("• "), 2)
		self.assertEqual(skip_advice([]), "")

	def test_export_now_joins_running_export(self):
		name = f"EXP-{frappe.generate_hash(length=8)}"
		with (
			patch.object(runner, "check_export_permission"),
			patch.object(runner.frappe, "enqueue") as enqueue,
			patch.object(runner, "is_job_enqueued", return_value=True) as enqueued,
		):
			first = runner.export_now(name)
			self.assertEqual(runner.export_now(name)["run_id"], first["run_id"])
			enqueue.assert_called_once()

			enqueued.return_value = False
			self.assertNotEqual(runner.export_now(name)["run_id"], first["run_id"])
			self.assertEqual(enqueue.call_count, 2)

	def test_progress_reports_result_or_lost_job(self):
		name = f"EXP-{frappe.generate_hash(length=8)}"
		progress = ExportProgress(name, "run-1")
		progress.save()
		with (
			patch.object(runner, "check_export_permission"),
			patch.object(runner, "is_job_enqueued", return_value=True) as enqueued,
		):
			self.assertEqual(runner.get_export_progress(name, "run-1")["stage"], "queued")
			enqueued.return_value = False
			lost = runner.get_export_progress(name, "run-1")
			self.assertEqual((lost["finished"], lost["result"]["last_run_status"]), (True, "Failed"))

			progress.finish({"last_run_status": "Success"})
			state = runner.get_export_progress(name, "run-1")
			self.assertEqual(state["result"], {"last_run_status": "Success"})

	def _set_shared_folders(self, ftp_path, drive_folder):
		frappe.db.set_single_value("Sales Channels Settings", "shared_images_ftp_path", ftp_path)
		frappe.db.set_single_value("Sales Channels Settings", "shared_images_drive_folder", drive_folder)

	def _set_shared_drive_token(self, token):
		doctype, field = "Sales Channels Settings", "shared_drive_refresh_token"
		if token:
			set_encrypted_password(doctype, doctype, token, field)
		else:
			remove_encrypted_password(doctype, doctype, field)
		frappe.db.set_single_value(doctype, field, "*" * len(token or ""))

	def _run_email_export(self, service, email_images, image):
		"""Run an Email export and return the image links from the catalog and the Drive service mock."""
		source_dir = self._write_images({"a.jpg": b"one"})
		# Read before get_doc is patched: get_single uses it.
		settings = frappe.get_single("Sales Channels Settings")
		export_doc = frappe._dict(
			name="EXP-EMAIL",
			export_method="Email",
			export_format="JSON",
			sales_channel="shop",
			email_images=email_images,
			email_recipients="partner@example.com",
		)
		catalog = {"items": [{"item_code": "ITEM-1", "images": [image]}], "skipped": []}
		with (
			patch.object(runner.frappe, "get_doc", return_value=export_doc),
			patch.object(runner.frappe, "sendmail") as sendmail,
			patch.object(runner, "build_catalog", return_value=catalog),
			patch.object(runner, "update_status"),
			patch.object(runner, "local_file_path", return_value=os.path.join(source_dir, "a.jpg")),
			patch.object(google_drive, "get_drive_service", return_value=service) as get_service,
			patch.object(google_drive, "MediaFileUpload"),
			patch.object(frappe, "get_single", return_value=settings),
		):
			runner.run_export(export_doc.name)
		content = sendmail.call_args.kwargs["attachments"][0]["fcontent"]
		return json.loads(content)["items"][0]["images"], get_service

	def _image_export(self, method, shared, **values):
		return frappe._dict(
			{"export_method": method, "include_images": 1, "use_shared_images_folder": shared, **values}
		)

	def _ftp_export(self, **values):
		export_doc = frappe._dict(
			{
				"name": "SAL-SCH-EXP-00001",
				"export_method": "FTP",
				"export_format": "JSON",
				"ftp_host": "ftp.example.com",
				"ftp_port": 21,
				"ftp_user": "user",
				"ftp_path": "/exports/",
				"ftp_passive": 1,
				"overwrite_existing_file": 1,
				**values,
			}
		)
		export_doc.get_password = lambda *args, **kwargs: ""
		return export_doc

	def _write_images(self, images):
		images_dir = tempfile.mkdtemp(dir=self.temp_dir)
		for filename, content in images.items():
			with open(os.path.join(images_dir, filename), "wb") as handle:
				handle.write(content)
		return images_dir

	def _catalog_package(self):
		path = os.path.join(self.temp_dir, "shop-catalog.json")
		with open(path, "wb") as handle:
			handle.write(b"{}")
		return {"filename": "shop-catalog.json", "path": path}

	def _send_ftp(self, overwrite):
		server = FakeFTPServer()
		with patch(f"{EXPORT}.connectors.ftp.FTP", server.connect_client):
			FTPConnector().send(self._ftp_export(overwrite_existing_file=overwrite), self._catalog_package())
		return server.stored

	def _upload_ftp(self, server, images, folder="shared/images"):
		"""Upload images and return the names that were actually sent."""
		server.stored.clear()
		with patch(f"{EXPORT}.connectors.ftp.FTP", server.connect_client):
			links = FTPConnector().upload_images(self._ftp_export(), folder, self._write_images(images))
		self.assertEqual(links, {name: f"ftp://ftp.example.com/{folder}/{name}" for name in images})
		return [path.removeprefix(f"{folder}/") for path in server.stored]

	def _run_export(self, server, channel, images, files, report=None):
		"""Run a whole export and return the image links from the uploaded catalog."""
		source_dir = self._write_images(files)
		export_doc = self._ftp_export(sales_channel=channel, include_images=1, use_shared_images_folder=1)
		catalog = {"items": [{"item_code": "ITEM-1", "images": images}], "skipped": []}
		with (
			patch(f"{EXPORT}.connectors.ftp.FTP", server.connect_client),
			patch.object(runner.frappe, "get_doc", return_value=export_doc),
			patch.object(runner.frappe, "log_error"),
			patch.object(runner, "build_catalog", return_value=catalog),
			patch.object(runner, "update_status"),
			patch.object(
				runner,
				"local_file_path",
				side_effect=lambda url: os.path.join(source_dir, os.path.basename(url)),
			),
		):
			runner.run_export(export_doc.name, report)
		return json.loads(server.files[f"exports/{channel}-catalog.json"])["items"][0]["images"]

	@contextmanager
	def _patch_drive(self, service):
		with (
			patch(f"{EXPORT}.connectors.google_drive.get_drive_service", return_value=service),
			patch(f"{EXPORT}.connectors.google_drive.MediaFileUpload", return_value=MagicMock()),
		):
			yield

	def _send_drive(self, service, overwrite):
		export_doc = frappe._dict(
			{
				"name": "SAL-SCH-EXP-00001",
				"export_method": "Google Drive",
				"drive_folder_id": "https://drive.google.com/drive/folders/folder-1",
				"overwrite_existing_file": overwrite,
			}
		)
		with self._patch_drive(service):
			GoogleDriveConnector().send(export_doc, self._catalog_package())

	def _http_error(self, status, reason):
		content = json.dumps({"error": {"code": status, "message": reason, "errors": [{"reason": reason}]}})
		return HttpError(Response({"status": status}), content.encode())

	def _drive_image(self, file_id, name, content):
		return {
			"id": file_id,
			"name": name,
			"size": str(len(content)),
			"md5Checksum": hashlib.md5(content).hexdigest(),
		}

	def _drive_service(self, files):
		service = MagicMock()
		service.files.return_value.list.return_value.execute.return_value = {"files": files}
		service.files.return_value.create.return_value.execute.return_value = {"id": "new-file"}
		service.permissions.return_value.list.return_value.execute.return_value = {"permissions": []}
		return service
