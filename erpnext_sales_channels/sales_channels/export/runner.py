# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import os
import shutil
import tempfile
from collections import OrderedDict

import frappe
from frappe import _
from frappe.utils import get_url, now_datetime
from frappe.utils.background_jobs import is_job_enqueued

from erpnext_sales_channels.sales_channels.export.builder import build_catalog, is_due
from erpnext_sales_channels.sales_channels.export.connectors import get_connector
from erpnext_sales_channels.sales_channels.export.errors import (
	ExportError,
	describe,
	explain_error,
	explain_lost_job,
	skip_advice,
	translate_skip_reason,
)
from erpnext_sales_channels.sales_channels.export.images import (
	images_storage,
	resolve_catalog_folder,
	resolve_images_folder,
)
from erpnext_sales_channels.sales_channels.export.progress import (
	ExportProgress,
	get_state,
)
from erpnext_sales_channels.sales_channels.export.renderers import catalog_generated_at, render_catalog

# The first upload of a large catalog can take hours.
EXPORT_TIMEOUT = 4 * 60 * 60


def run_export(export_name, report=None):
	"""Run the export. report(**values) receives progress, see ExportProgress."""
	report = report or (lambda **values: None)
	export_doc = frappe.get_doc("Sales Channel Export", export_name)
	temp_dir = tempfile.mkdtemp(prefix="sales-channel-export-")
	catalog = {"items": [], "skipped": []}
	status = "Failed"
	error = ""
	service = None
	try:
		resolve_catalog_folder(export_doc)
		images_folder = resolve_images_folder(export_doc)
		report(stage="processing")
		catalog = build_catalog(
			export_doc.sales_channel,
			on_progress=lambda done, total: report(items_processed=done, items_total=total),
		)
		if images_folder:
			drop_missing_images(catalog)
		if not catalog["items"]:
			status = "Failed"
			error = empty_catalog_report(catalog)
			return catalog

		connector = get_connector(export_doc.export_method)
		image_links = None
		if images_folder:
			images_dir = os.path.join(temp_dir, "images")
			os.makedirs(images_dir, exist_ok=True)
			image_names = copy_images(catalog["items"], images_dir)
			# Images go first, so the catalog never links to a file that is not uploaded yet.
			images_total = len(os.listdir(images_dir))
			exported = []

			def on_uploaded(filename):
				exported.append(filename)
				report(images_exported=len(exported))

			report(stage="uploading", images_total=images_total)
			service = images_storage(export_doc)
			uploaded = connector.upload_images(export_doc, images_folder, images_dir, on_uploaded)
			image_links = [[uploaded[name] for name in names] for names in image_names]

		report(stage="sending")
		catalog["generated_at"] = catalog_generated_at()
		rendered = render_catalog(catalog, export_doc.export_format, image_links)
		filename = f"{frappe.scrub(export_doc.sales_channel)}-catalog.{rendered['extension']}"
		path = os.path.join(temp_dir, filename)
		with open(path, "wb") as handle:
			handle.write(rendered["content"])

		service = export_doc.export_method
		connector.send(
			export_doc,
			{
				"filename": filename,
				"content": rendered["content"],
				"path": path,
			},
		)
		report(stage="sent", data_files_exported=1)
		status = "Success"
		error = ""
		return catalog
	except Exception as exc:
		status = "Failed"
		error = explain_error(exc, export_doc, service)
		frappe.log_error(title="Sales Channel Export", message=frappe.get_traceback())
		raise ExportError(error) from exc
	finally:
		update_status(export_name, catalog, status, error)
		shutil.rmtree(temp_dir, ignore_errors=True)


def skipped_lines(skipped):
	lines = []
	for row in skipped or []:
		code = row.get("item_code") or "-"
		reason = translate_skip_reason(row.get("reason") or _("Unknown reason"))
		lines.append(f"{code}: {reason}")
	return "\n".join(lines)


def skipped_summary(skipped):
	counts = OrderedDict()
	for row in skipped or []:
		reason = translate_skip_reason(row.get("reason") or _("Unknown reason"))
		counts[reason] = counts.get(reason, 0) + 1
	return "\n".join(_("{0}: {1}").format(reason, count) for reason, count in counts.items())


def skipped_report(skipped):
	summary = skipped_summary(skipped)
	lines = skipped_lines(skipped)
	if summary and lines:
		return f"{summary}\n\n{lines}"
	return summary or lines


def missing_images_summary(catalog):
	missing = catalog.get("missing_images") or []
	return _("Photos left out, file is missing: {0}").format(len(missing)) if missing else ""


def missing_images_report(catalog):
	lines = [f"{row['item_code']}: {row['image']}" for row in catalog.get("missing_images") or []]
	return "\n".join([missing_images_summary(catalog), *lines]) if lines else ""


def empty_catalog_report(catalog):
	skipped = catalog.get("skipped")
	return "\n\n".join(
		part for part in (no_items_message(skipped), skip_advice(skipped), skipped_report(skipped)) if part
	)


def no_items_message(skipped):
	if skipped:
		return _("No items to export.")
	return describe(
		_("No items to export."),
		[_("The Sales Channel has Items, and they are not disabled in the channel.")],
	)


def update_status(export_name, catalog, status, error):
	skipped = catalog.get("skipped") or []
	summary = error or "\n\n".join(
		part for part in (skipped_report(skipped), missing_images_report(catalog)) if part
	)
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


def drop_missing_images(catalog):
	"""Remove images that have no file on disk, and skip items that have no other images."""
	items = []
	missing_images = []
	for item in catalog["items"]:
		available = []
		missing = []
		for image in item["images"]:
			source = local_file_path(image)
			(available if source and os.path.isfile(source) else missing).append(image)
		if not available:
			catalog["skipped"].append({"item_code": item["item_code"], "reason": "Image files are missing"})
			continue
		missing_images.extend({"item_code": item["item_code"], "image": image} for image in missing)
		items.append({**item, "images": available})
	catalog["items"] = items
	catalog["missing_images"] = missing_images


def copy_images(items, images_dir):
	"""Copy each source image once and return the file names per item, in the channel's order.

	The name comes from the source file, so all channels refer to the same uploaded image.
	"""
	names = []
	for item in items:
		item_names = []
		for image in item["images"]:
			source = local_file_path(image)
			filename = os.path.basename(source)
			target = os.path.join(images_dir, filename)
			if not os.path.exists(target):
				shutil.copy(source, target)
			item_names.append(filename)
		names.append(item_names)
	return names


def local_file_path(file_url):
	# Not urlparse: File URLs are stored unquoted, and it would cut a name at "#" or "?".
	if "/files/" not in file_url:
		return None
	filename = file_url.rsplit("/files/", 1)[-1]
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
	"""Start the export in the background, or join the one that is already running."""
	check_export_permission(sales_channel_export)
	state = get_state(sales_channel_export)
	if state and not state["finished"] and is_job_enqueued(_job_id(state["run_id"])):
		return state

	progress = ExportProgress(sales_channel_export, frappe.generate_hash(length=16))
	progress.save()
	run_id = progress.state["run_id"]
	frappe.enqueue(
		run_export_job,
		queue="long",
		timeout=EXPORT_TIMEOUT,
		job_id=_job_id(run_id),
		export_name=sales_channel_export,
		run_id=run_id,
		site_url=get_url(),
		lang=frappe.local.lang,
	)
	return progress.state


@frappe.whitelist()
def get_export_progress(sales_channel_export, run_id):
	check_export_permission(sales_channel_export)
	state = get_state(sales_channel_export)
	if _is_final(state, run_id):
		return state
	if is_job_enqueued(_job_id(run_id)):
		return state if state and state["run_id"] == run_id else {"run_id": run_id, "finished": False}

	# The job may have finished between the two checks above.
	state = get_state(sales_channel_export)
	if _is_final(state, run_id):
		return state
	return {
		"run_id": run_id,
		"finished": True,
		"result": {
			"last_run_status": "Failed",
			"details": explain_lost_job(),
		},
	}


def run_export_job(export_name, run_id, site_url=None, lang=None):
	if lang:
		frappe.local.lang = lang
	if site_url and not (frappe.local.conf.host_name or frappe.local.conf.hostname):
		# There is no web request here, so keep the address the user opened for links to ERPNext files.
		frappe.local.conf.host_name = site_url

	progress = ExportProgress(export_name, run_id)
	try:
		catalog = run_export(export_name, progress.update)
		result = export_result(export_name, catalog)
	except Exception as exc:
		# run_export has already logged the error and saved it in the export.
		frappe.db.rollback()
		result = {"last_run_status": "Failed", "details": explain_error(exc)}
	progress.finish(result)


def export_result(export_name, catalog):
	result = frappe.db.get_value(
		"Sales Channel Export",
		export_name,
		["last_run_status", "last_exported_count", "last_skipped_count"],
		as_dict=True,
	)
	skipped = catalog.get("skipped")
	parts = [
		"" if catalog["items"] else no_items_message(skipped),
		skipped_summary(skipped),
		missing_images_summary(catalog),
		skip_advice(skipped),
	]
	result["details"] = "\n\n".join(part for part in parts if part)
	return dict(result)


def check_export_permission(export_name):
	export_doc = frappe.get_doc("Sales Channel Export", export_name)
	if not (
		frappe.has_permission("Sales Channel Export", "read", export_doc)
		or frappe.has_permission("Sales Channel Export", "write", export_doc)
	):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def _job_id(run_id):
	return f"sales_channel_export:{run_id}"


def _is_final(state, run_id):
	return bool(state and state["run_id"] == run_id and state["finished"])
