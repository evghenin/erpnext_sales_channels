# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import json

import frappe
from frappe.integrations import google_oauth

from erpnext_sales_channels.sales_channels.export.connectors.google_drive import authorize_access


@frappe.whitelist(methods=["GET"])
def callback(state: str, code: str | None = None, error: str | None = None):
	parsed = get_export_oauth_state(state)
	if parsed:
		return complete_export_authorization(parsed, code, error)

	return google_oauth.callback(state, code, error)


def get_export_oauth_state(state: str) -> dict | None:
	"""Return Sales Channel Export OAuth state from a cache token or legacy JSON."""
	cached = peek_cached_oauth_state(state)
	if isinstance(cached, dict):
		if not cached.get("sales_channel_export"):
			return None
		consumed = consume_cached_oauth_state(state)
		return consumed if isinstance(consumed, dict) else None

	parsed = parse_json_oauth_state(state)
	if isinstance(parsed, dict) and parsed.get("sales_channel_export"):
		return parsed
	return None


def peek_cached_oauth_state(state: str):
	prefix = getattr(google_oauth, "GOOGLE_OAUTH_STATE_CACHE_PREFIX", None)
	if not prefix or not state:
		return None
	return frappe.cache.get_value(f"{prefix}:{state}", expires=True)


def consume_cached_oauth_state(state: str):
	consume = getattr(google_oauth, "consume_google_oauth_state", None)
	if not consume:
		return None
	return consume(state)


def parse_json_oauth_state(state: str):
	if not state:
		return None
	try:
		return json.loads(state)
	except (TypeError, ValueError):
		return None


def complete_export_authorization(parsed: dict, code: str | None, error: str | None):
	redirect = parsed.get("redirect") or "/app"
	if not error and code:
		authorize_access(parsed["sales_channel_export"], reauthorize=0, code=code)
		frappe.db.commit()
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = redirect
