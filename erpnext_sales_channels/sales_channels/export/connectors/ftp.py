# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import os
import re
from ftplib import FTP, error_perm
from urllib.parse import quote

import frappe
from frappe import _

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

# Without it, a wrong passive mode setting would hang the export instead of failing.
TIMEOUT = 60


class FTPConnector:
	def send(self, export_doc, package):
		ftp = self._connect(export_doc)
		self._cwd(ftp, export_doc.ftp_path or "")

		filename = catalog_upload_filename(
			package["filename"],
			should_overwrite_existing_file(export_doc),
		)
		with open(package["path"], "rb") as handle:
			ftp.storbinary(f"STOR {filename}", handle)
		ftp.quit()

	def upload_images(self, export_doc, folder, images_dir, on_uploaded=None):
		"""Upload missing or changed images and return {file name: full link}."""
		ftp = self._connect(export_doc)
		self._cwd(ftp, folder)

		storage_key = images_storage_key(
			"FTP", export_doc.ftp_host, _port(export_doc), export_doc.ftp_user, folder
		)
		stored = load_image_fingerprints(storage_key)
		filenames = sorted(os.listdir(images_dir))
		remote_files = list_ftp_files(ftp, filenames)
		hash_command = _ftp_hash_command(ftp) if remote_files else None

		links = {}
		current = {}
		try:
			for filename in filenames:
				file_path = os.path.join(images_dir, filename)
				fingerprint = file_fingerprint(file_path)
				remote_info = remote_files.get(filename)
				if remote_info and hash_command and remote_info["size"] in {None, fingerprint["size"]}:
					remote_info["md5"] = _ftp_file_md5(ftp, filename, hash_command)

				if not remote_image_matches(fingerprint, remote_info, stored.get(filename)):
					with open(file_path, "rb") as handle:
						ftp.storbinary(f"STOR {filename}", handle)
				current[filename] = fingerprint
				links[filename] = ftp_image_url(export_doc, folder, filename)
				if on_uploaded:
					on_uploaded(filename)
		finally:
			# Keep what was uploaded even if a later image fails.
			save_image_fingerprints(storage_key, current)
		ftp.quit()
		return links

	def _connect(self, export_doc):
		if not export_doc.ftp_host or not export_doc.ftp_user:
			frappe.throw(_("Fill in Host and User in the FTP section of this export."))

		password = export_doc.get_password("ftp_password", raise_exception=False) or ""
		ftp = FTP()
		ftp.connect(export_doc.ftp_host, _port(export_doc), timeout=TIMEOUT)
		ftp.login(export_doc.ftp_user, password)
		if export_doc.ftp_passive:
			ftp.set_pasv(True)
		return ftp

	def _cwd(self, ftp, path):
		for part in path.split("/"):
			if not part:
				continue
			try:
				ftp.cwd(part)
			except error_perm:
				ftp.mkd(part)
				ftp.cwd(part)


def ftp_image_url(export_doc, folder, filename):
	port = _port(export_doc)
	host = export_doc.ftp_host if port == 21 else f"{export_doc.ftp_host}:{port}"
	return f"ftp://{host}/{quote(f'{folder}/{filename}')}"


def _port(export_doc):
	return int(export_doc.ftp_port or 21)


def list_ftp_files(ftp, filenames):
	"""Return {file name: {"size": size or None}} for those of the given files that are on the server."""
	wanted = set(filenames)
	files = {}
	entries = _mlsd_entries(ftp)
	if entries is not None:
		for name, facts in entries:
			base = os.path.basename((name or "").rstrip("/"))
			if base in wanted and facts.get("type") in {None, "file"}:
				files[base] = {"size": _as_int(facts.get("size"))}
		_set_binary_mode(ftp)
		return files

	try:
		names = ftp.nlst()
	except error_perm:
		return files

	# Listing switches the connection to text mode, where servers refuse SIZE.
	_set_binary_mode(ftp)
	for name in names:
		base = os.path.basename((name or "").rstrip("/"))
		if base not in wanted:
			continue
		try:
			size = ftp.size(base)
		except Exception:
			size = None
		files[base] = {"size": _as_int(size)}
	return files


def _mlsd_entries(ftp):
	try:
		return list(ftp.mlsd())
	except Exception:
		return None


def _set_binary_mode(ftp):
	ftp.voidcmd("TYPE I")


def _as_int(value):
	try:
		return int(value)
	except (TypeError, ValueError):
		return None


def _ftp_hash_command(ftp):
	try:
		features = (ftp.sendcmd("FEAT") or "").upper()
	except Exception:
		return None
	if "XMD5" in features:
		return "XMD5"
	if "HASH" in features:
		return "HASH"
	return None


def _ftp_file_md5(ftp, filename, command):
	try:
		response = ftp.sendcmd(f"{command} {filename}") or ""
	except Exception:
		return None
	# The reply may repeat the file name, which can itself look like a hash.
	match = re.search(r"\b([0-9a-fA-F]{32})\b", response.replace(filename, ""))
	return match.group(1).lower() if match else None
