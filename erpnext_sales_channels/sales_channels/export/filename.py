# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import os
from datetime import datetime, timezone

from frappe.utils import cint


def should_overwrite_existing_file(export_doc):
	value = export_doc.get("overwrite_existing_file")
	if value is None:
		return True
	return bool(cint(value))


def catalog_upload_filename(filename, overwrite, now=None):
	if overwrite:
		return filename

	stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%d%H%M%S")
	stem, ext = os.path.splitext(filename)
	return f"{stem}-{stamp}{ext}"
