# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from erpnext_sales_channels.sales_channels.content import clean_translation_descriptions, validate_item_images
from erpnext_sales_channels.sales_channels.item_image import set_item_image
from erpnext_sales_channels.sales_channels.languages import get_global_languages, merge_language_rows


class ItemContent(Document):
	def validate(self):
		set_item_image(self, "item")
		merge_language_rows(
			self,
			"translations",
			get_global_languages(),
			["item_name", "description"],
		)
		clean_translation_descriptions(self.translations)
		validate_item_images(self.item, self.images)
