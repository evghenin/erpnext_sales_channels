# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import os
import shutil
import tempfile
from collections import OrderedDict
from urllib.parse import urlparse

import frappe
from frappe import _
from frappe.utils import now_datetime

from erpnext_sales_channels.sales_channels.export.builder import build_catalog, is_due
from erpnext_sales_channels.sales_channels.export.connectors import get_connector
from erpnext_sales_channels.sales_channels.export.renderers import catalog_generated_at, render_catalog


def run_export(export_name):
	export_doc = frappe.get_doc("Sales Channel Export", export_name)
	temp_dir = tempfile.mkdtemp(prefix="sales-channel-export-")
	catalog = {"items": [], "skipped": []}
	status = "Failed"
	error = ""
	try:
		catalog = build_catalog(export_doc.sales_channel)
		if not catalog["items"]:
			status = "Failed"
			error = empty_catalog_report(catalog)
			return catalog

		image_paths = None
		images_dir = None
		if export_doc.include_images and export_doc.export_method in {"FTP", "Google Drive"}:
			images_dir = os.path.join(temp_dir, "images")
			os.makedirs(images_dir, exist_ok=True)
			image_paths = copy_images(catalog["items"], images_dir)

		catalog["generated_at"] = catalog_generated_at()
		rendered = render_catalog(catalog, export_doc.export_format, image_paths)
		filename = f"{frappe.scrub(export_doc.sales_channel)}-catalog.{rendered['extension']}"
		path = os.path.join(temp_dir, filename)
		with open(path, "wb") as handle:
			handle.write(rendered["content"])

		get_connector(export_doc.export_method).send(
			export_doc,
			{
				"filename": filename,
				"content": rendered["content"],
				"path": path,
				"images_dir": images_dir,
			},
		)
		status = "Success"
		error = ""
		return catalog
	except Exception as exc:
		status = "Failed"
		error = str(exc)
		frappe.log_error(title="Sales Channel Export", message=frappe.get_traceback())
		raise
	finally:
		update_status(export_name, catalog, status, error)
		shutil.rmtree(temp_dir, ignore_errors=True)


def skipped_lines(skipped):
	lines = []
	for row in skipped or []:
		code = row.get("item_code") or "-"
		reason = row.get("reason") or _("Unknown reason")
		lines.append(f"{code}: {reason}")
	return "\n".join(lines)


def skipped_summary(skipped):
	counts = OrderedDict()
	for row in skipped or []:
		reason = row.get("reason") or _("Unknown reason")
		counts[reason] = counts.get(reason, 0) + 1
	return "\n".join(_("{0}: {1}").format(reason, count) for reason, count in counts.items())


def skipped_report(skipped):
	summary = skipped_summary(skipped)
	lines = skipped_lines(skipped)
	if summary and lines:
		return f"{summary}\n\n{lines}"
	return summary or lines


def empty_catalog_report(catalog):
	parts = [_("No items to export.")]
	detail = skipped_report(catalog.get("skipped"))
	if detail:
		parts.append(detail)
	return "\n\n".join(parts)


def update_status(export_name, catalog, status, error):
	skipped = catalog.get("skipped") or []
	summary = error
	if skipped and not summary:
		summary = skipped_report(skipped)
	frappe.db.set_value(
		"Sales Channel Export",
		export_name,
		{
			"last_run_on": now_datetime(),
			"last_run_status": status,
			"last_exported_count": len(catalog.get("items") or []),
			"last_skipped_count": len(skipped),
			"last_error": summary,
		},
		update_modified=False,
	)
	frappe.db.commit()


def copy_images(items, images_dir):
	paths = []
	for item in items:
		item_paths = []
		for index, image in enumerate(item.get("images") or [], start=1):
			source = local_file_path(image)
			extension = os.path.splitext(source or image)[1] or ".jpg"
			filename = f"{frappe.scrub(item['item_code'])}-{index}{extension}"
			if source and os.path.exists(source):
				shutil.copy(source, os.path.join(images_dir, filename))
			item_paths.append(f"images/{filename}")
		paths.append(item_paths)
	return paths


def local_file_path(file_url):
	path = urlparse(file_url).path if "://" in file_url else file_url
	if "/files/" not in path:
		return None
	filename = path.rsplit("/files/", 1)[-1]
	return frappe.get_site_path("public", "files", filename)


def run_due_exports():
	now = now_datetime()
	for name in frappe.get_all("Sales Channel Export", filters={"disabled": 0}, pluck="name"):
		export_doc = frappe.get_doc("Sales Channel Export", name)
		if not is_due(export_doc, now):
			continue
		try:
			run_export(name)
		except Exception:
			frappe.log_error(title="Sales Channel Export Schedule", message=frappe.get_traceback())


@frappe.whitelist()
def export_now(sales_channel_export):
	export_doc = frappe.get_doc("Sales Channel Export", sales_channel_export)
	if not (
		frappe.has_permission("Sales Channel Export", "read", export_doc)
		or frappe.has_permission("Sales Channel Export", "write", export_doc)
	):
		frappe.throw(_("Not permitted"), frappe.PermissionError)

	catalog = {"items": [], "skipped": []}
	try:
		catalog = run_export(export_doc.name) or catalog
	except Exception as exc:
		# frappe.throw already queued the original message; wrapping it again duplicates the dialog.
		if frappe.message_log:
			raise
		frappe.throw(_("Export failed: {0}").format(exc))

	result = frappe.db.get_value(
		"Sales Channel Export",
		export_doc.name,
		["last_run_status", "last_exported_count", "last_skipped_count", "last_error"],
		as_dict=True,
	)
	summary = skipped_summary(catalog.get("skipped"))
	if result.last_run_status == "Failed":
		headline = (result.last_error or "").split("\n", 1)[0]
		if headline and ": " not in headline:
			summary = "\n".join(part for part in (headline, summary) if part)
	result["skip_summary"] = summary
	return result
