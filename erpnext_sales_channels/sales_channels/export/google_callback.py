# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import json

import frappe
from frappe.integrations import google_oauth

from erpnext_sales_channels.sales_channels.export.connectors.google_drive import (
	authorize_access,
	complete_shared_drive_authorization,
)


@frappe.whitelist(methods=["GET"])
def callback(state: str, code: str | None = None, error: str | None = None):
	parsed = get_export_oauth_state(state)
	if parsed:
		return complete_export_authorization(parsed, code, error)

	return google_oauth.callback(state, code, error)


def get_export_oauth_state(state: str) -> dict | None:
	"""Return this app's OAuth state (export or settings) from a cache token or legacy JSON."""
	cached = peek_cached_oauth_state(state)
	if isinstance(cached, dict):
		if not is_own_oauth_state(cached):
			return None
		consumed = consume_cached_oauth_state(state)
		return consumed if isinstance(consumed, dict) else None

	parsed = parse_json_oauth_state(state)
	if isinstance(parsed, dict) and is_own_oauth_state(parsed):
		return parsed
	return None


def is_own_oauth_state(state: dict) -> bool:
	return bool(state.get("sales_channel_export") or state.get("sales_channels_settings"))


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
		if parsed.get("sales_channels_settings"):
			complete_shared_drive_authorization(parsed["sales_channels_settings"], code)
		else:
			authorize_access(parsed["sales_channel_export"], reauthorize=0, code=code)
		frappe.db.commit()
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = redirect
