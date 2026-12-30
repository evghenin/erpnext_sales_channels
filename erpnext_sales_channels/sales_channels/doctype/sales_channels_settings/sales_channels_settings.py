# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from erpnext_sales_channels.sales_channels.languages import (
	delete_language_content,
	language_has_content,
	language_used_on_channel,
)


class SalesChannelsSettings(Document):
	def validate(self):
		self.validate_languages()
		self.validate_removed_languages()

	def on_update(self):
		self.delete_removed_language_content()
		if self.confirm_language_deletion:
			frappe.db.set_single_value("Sales Channels Settings", "confirm_language_deletion", 0)
			self.confirm_language_deletion = 0

	def validate_languages(self):
		seen = set()
		for row in self.languages:
			if not row.language:
				continue
			if row.language in seen:
				frappe.throw(_("Language {0} is added more than once.").format(frappe.bold(row.language)))
			seen.add(row.language)

	def validate_removed_languages(self):
		removed = self.get_removed_languages()
		if not removed:
			return

		blocked = []
		for language in removed:
			if language_used_on_channel(language) or language_has_content(language):
				blocked.append(language)

		if blocked and not self.confirm_language_deletion:
			frappe.throw(
				_(
					"Language {0} is used on a Sales Channel or has saved content. Confirm deletion to remove it and its translations."
				).format(frappe.bold(", ".join(blocked)))
			)

	def delete_removed_language_content(self):
		if not self.confirm_language_deletion:
			return

		for language in self.get_removed_languages():
			delete_language_content(language)

	def get_removed_languages(self):
		previous = set()
		doc_before_save = self.get_doc_before_save()
		if doc_before_save:
			previous = {row.language for row in doc_before_save.languages if row.language}

		current = {row.language for row in self.languages if row.language}
		return sorted(previous - current)
