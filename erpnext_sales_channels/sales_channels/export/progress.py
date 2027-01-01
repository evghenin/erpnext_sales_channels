# Copyright (c) 2027, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import time

import frappe

# Longer than the job itself may run, so the state never disappears under a working export.
STATE_TTL = 6 * 60 * 60
EVENT = "sales_channel_export_progress"
SAVE_INTERVAL = 0.3


class ExportProgress:
	"""Progress of one manual export, sent to the user in real time and kept in the cache."""

	def __init__(self, export_name, run_id):
		self.export_name = export_name
		self.state = {
			"run_id": run_id,
			"stage": "queued",
			"finished": False,
			"items_total": 0,
			"items_processed": 0,
			"data_files_total": 1,
			"data_files_exported": 0,
			"images_total": 0,
			"images_exported": 0,
			"result": None,
		}
		self.saved_at = 0

	def update(self, **values):
		stage_changed = values.get("stage", self.state["stage"]) != self.state["stage"]
		self.state.update(values)
		if stage_changed or time.monotonic() - self.saved_at >= SAVE_INTERVAL:
			self.save()

	def finish(self, result):
		self.state.update(stage="finished", finished=True, result=result)
		self.save()

	def save(self):
		frappe.cache.set_value(_cache_key(self.export_name), self.state, expires_in_sec=STATE_TTL)
		frappe.publish_realtime(EVENT, self.state, user=frappe.session.user)
		self.saved_at = time.monotonic()


def get_state(export_name):
	return frappe.cache.get_value(_cache_key(export_name), expires=True)


def _cache_key(export_name):
	return f"sales_channel_export_progress:{export_name}"
