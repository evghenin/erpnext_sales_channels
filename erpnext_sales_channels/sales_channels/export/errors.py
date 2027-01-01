# Copyright (c) 2027, Evgheni Nemerenco and contributors
# For license information, please see license.txt

"""Turn technical export errors into a description of the problem and advice on how to fix it."""

import errno
import ftplib
import re
import smtplib
import socket

import frappe
from frappe import _
from frappe.email.smtp import InvalidEmailCredentials
from frappe.integrations.google_oauth import GoogleAuthenticationError
from frappe.utils import strip_html
from google.auth.exceptions import RefreshError, TransportError
from googleapiclient.errors import HttpError
from httplib2 import HttpLib2Error
from rq.timeouts import JobTimeoutException

LOCAL_FILE_ERRORS = {errno.ENOSPC, errno.EDQUOT, errno.EACCES, errno.EROFS, errno.ENOENT}


class ExportError(frappe.ValidationError):
	"""An error whose text is already written for the user."""


def describe(problem, hints=(), details=None):
	parts = [problem]
	if hints:
		parts.append("\n".join([_("What to check:"), *(f"• {hint}" for hint in hints)]))
	if details:
		parts.append(_("Technical details: {0}").format(strip_html(str(details)).strip()))
	return "\n\n".join(parts)


def explain_error(exc, export_doc=None, service=None):
	"""Describe the error. service is what the export was talking to: FTP, Google Drive, Email or None."""
	if isinstance(exc, ExportError):
		return str(exc)
	if isinstance(exc, JobTimeoutException):
		return describe(
			_("The export took too long and was stopped."),
			[
				_("Run the export again: photos that are already uploaded will not be sent twice."),
				_("Check the connection speed between the ERPNext server and the destination."),
			],
			exc,
		)
	if isinstance(exc, OSError) and exc.errno in LOCAL_FILE_ERRORS:
		return describe(
			_("The ERPNext server could not read or write a file."),
			[
				_("Check that the ERPNext server has free disk space."),
				_("Ask the administrator to check access rights to the site's files folder."),
			],
			exc,
		)

	explain = {"FTP": _explain_ftp, "Google Drive": _explain_google, "Email": _explain_email}.get(service)
	text = explain(exc, export_doc) if explain else None
	if text:
		return text
	if isinstance(exc, frappe.ValidationError) and str(exc):
		return strip_html(str(exc))
	return describe(
		_("An unexpected error stopped the export."),
		[
			_("Try to run the export again."),
			_(
				"If the error repeats, send the latest Sales Channel Export entry from Error Log to the administrator."
			),
		],
		f"{type(exc).__name__}: {exc}",
	)


def _explain_ftp(exc, export_doc):
	server = f"{export_doc.ftp_host}:{export_doc.ftp_port or 21}"
	check_host = _("Host and Port in the export settings are correct. The usual FTP port is 21.")
	check_firewall = _("The firewall or hosting provider allows connections from the ERPNext server.")
	text = str(exc)

	if isinstance(exc, ftplib.Error) and re.search(r"\b(tls|ssl|encrypt\w*|cleartext)\b", text, re.I):
		return describe(
			_(
				"FTP server {0} accepts only encrypted connections (FTPS), which the export does not support."
			).format(server),
			[
				_(
					"Ask the server administrator to allow plain FTP for this user, or choose another export method."
				)
			],
			exc,
		)
	if isinstance(exc, ftplib.error_perm) and text.startswith("530"):
		return describe(
			_("FTP server {0} did not accept the user name or password.").format(server),
			[
				_("User and Password in the export settings are correct. Enter the password again."),
				_("The account is active on the FTP server and may connect from the ERPNext server."),
			],
			exc,
		)
	if isinstance(exc, ftplib.Error) and text.startswith(("452", "552")):
		return describe(
			_("There is not enough space on FTP server {0}.").format(server),
			[_("Free up space on the FTP server or increase the quota of this user.")],
			exc,
		)
	if isinstance(exc, ftplib.error_perm) and text.startswith(("550", "553")):
		return describe(
			_("FTP server {0} did not allow opening the folder or saving the file.").format(server),
			[
				_(
					"Remote Path and the images folder are correct. Both start from the FTP user's root folder."
				),
				_("The FTP user may create folders and write and overwrite files there."),
				_("The FTP server has free space."),
			],
			exc,
		)
	if isinstance(exc, ftplib.Error) and text.startswith("421"):
		return describe(
			_("FTP server {0} is busy or has closed the connection.").format(server),
			[
				_("Wait a few minutes and run the export again."),
				_("The limit of simultaneous connections for this FTP user is not reached."),
			],
			exc,
		)
	if isinstance(exc, ftplib.Error) and text.startswith(("425", "426")):
		return describe(
			_("FTP server {0} could not open a connection for file transfer.").format(server),
			[_("Switch Passive Mode in the export settings and try again."), check_firewall],
			exc,
		)
	if isinstance(exc, ftplib.Error):
		return describe(
			_("FTP server {0} returned an error.").format(server),
			[
				_("Wait a few minutes and run the export again."),
				_("If the error repeats, send the technical details to the FTP server administrator."),
			],
			exc,
		)
	if isinstance(exc, socket.gaierror | UnicodeError):
		return describe(
			_("FTP server {0} was not found.").format(export_doc.ftp_host),
			[
				_(
					"Host in the export settings has no typos. Enter only the name, without ftp:// and folders."
				),
				_("The ERPNext server has internet access and working DNS."),
			],
			exc,
		)
	if isinstance(exc, ConnectionRefusedError):
		return describe(
			_("Could not connect to FTP server {0}: the connection was refused.").format(server),
			[
				check_host,
				_("The FTP server is running. SFTP (port 22) is not supported."),
				check_firewall,
			],
			exc,
		)
	if isinstance(exc, TimeoutError):
		return describe(
			_("FTP server {0} did not respond in time.").format(server),
			[
				check_host,
				_("Switch Passive Mode in the export settings and try again."),
				check_firewall,
			],
			exc,
		)
	if isinstance(exc, OSError | EOFError):
		return describe(
			_("The connection to FTP server {0} was lost or could not be opened.").format(server),
			[
				_("Run the export again: photos that are already uploaded will not be sent twice."),
				check_host,
				check_firewall,
			],
			f"{type(exc).__name__}: {exc}",
		)


def _explain_google(exc, export_doc):
	if isinstance(exc, GoogleAuthenticationError | RefreshError) or _google_status(exc) == 401:
		if export_doc.export_method == "Email":
			place = _("Open Sales Channels Settings and authorize Google Drive access again.")
		else:
			place = _("Open this export and authorize Google Drive access again.")
		return describe(
			_(
				"Google no longer accepts the saved access to Google Drive. It may have expired or been revoked."
			),
			[place, _("Client ID and Client Secret in Google Settings are correct.")],
			exc,
		)
	if isinstance(exc, HttpError):
		return _explain_google_response(exc)
	if isinstance(exc, OSError | HttpLib2Error | TransportError):
		return describe(
			_("Could not connect to Google Drive."),
			[
				_("The ERPNext server has internet access and working DNS."),
				_("The firewall allows HTTPS connections to googleapis.com."),
				_("Run the export again: photos that are already uploaded will not be sent twice."),
			],
			exc,
		)


def _explain_google_response(exc):
	status = _google_status(exc)
	text = f"{exc} {(exc.content or b'').decode(errors='replace')}"
	if "storageQuotaExceeded" in text:
		return describe(
			_("There is no free space left in Google Drive."),
			[
				_(
					"Free up space in the Google account used for the export, empty its trash, or buy more storage."
				)
			],
			exc,
		)
	if "accessNotConfigured" in text or "SERVICE_DISABLED" in text:
		return describe(
			_("Google Drive API is turned off in the Google Cloud project."),
			[_("Enable Google Drive API in Google Cloud Console, wait a few minutes and try again.")],
			exc,
		)
	if status == 429 or "ateLimitExceeded" in text:
		return describe(
			_("Google Drive has temporarily limited the number of requests."),
			[_("Wait a few minutes and run the export again.")],
			exc,
		)
	if status == 404:
		return describe(
			_("The Google Drive folder was not found."),
			[
				_("The folder link or ID is correct and the folder is not deleted."),
				_("The folder is shared with the Google account used for the export, with the Editor role."),
			],
			exc,
		)
	if status == 403:
		return describe(
			_("Google Drive did not allow access to the folder or file."),
			[
				_("The folder is shared with the Google account used for the export, with the Editor role."),
				_("Authorize Google Drive access again and allow all requested permissions."),
			],
			exc,
		)
	if status >= 500:
		return describe(
			_("Google Drive is temporarily unavailable."),
			[_("Wait a few minutes and run the export again.")],
			exc,
		)
	return describe(
		_("Google Drive rejected the request."),
		[
			_("The folder link or ID is correct and the folder is not deleted."),
			_("If the error repeats, send the technical details to the administrator."),
		],
		exc,
	)


def _google_status(exc):
	return int(exc.resp.status) if isinstance(exc, HttpError) else None


def _explain_email(exc, export_doc):
	check_queue = _("See the message in Email Queue before you retry: ERPNext may send it again by itself.")
	if isinstance(exc, InvalidEmailCredentials):
		return describe(
			_("The mail server did not accept the user name or password."),
			[
				_("Login and password in the outgoing Email Account are correct."),
				_("Gmail and some other services need an app password instead of the usual one."),
				check_queue,
			],
			exc,
		)
	if isinstance(exc, frappe.OutgoingEmailError):
		return describe(
			_("The email could not be sent: outgoing mail is not set up correctly."),
			[
				_("Email Account has an account with Enable Outgoing and Default Outgoing turned on."),
				_("The mail server, port, login and password of this account are correct."),
			],
			exc,
		)
	if isinstance(exc, frappe.InvalidEmailAddressError | smtplib.SMTPRecipientsRefused):
		return describe(
			_("The mail server or ERPNext did not accept a recipient address."),
			[_("Recipients in the export settings have no typos and are separated by commas.")],
			exc,
		)
	if isinstance(exc, smtplib.SMTPSenderRefused):
		return describe(
			_("The mail server did not accept the sender address."),
			[
				_("The address in the outgoing Email Account matches its login and may send mail."),
				check_queue,
			],
			exc,
		)
	if isinstance(exc, smtplib.SMTPException):
		return describe(
			_("The mail server did not accept the email."),
			[
				_("The catalog file does not exceed the attachment size limit of the mail server."),
				_("The sending limit of the mail account is not reached."),
				check_queue,
			],
			exc,
		)
	# Frappe wraps connection errors in its own message.
	if isinstance(exc, OSError) or isinstance(exc.__context__, OSError):
		return describe(
			_("Could not connect to the mail server."),
			[
				_("The mail server, port and SSL/TLS options in the outgoing Email Account are correct."),
				_("The firewall or hosting provider allows outgoing mail connections."),
				check_queue,
			],
			exc,
		)


def explain_lost_job():
	return describe(
		_("The export stopped before it finished."),
		[
			_("Run the export again: photos that are already uploaded will not be sent twice."),
			_("The background worker was not restarted during the export and has enough memory."),
			_("Error Log has no new Sales Channel Export entries."),
		],
	)


def _skip_reasons():
	"""Reasons from build_catalog and the advice for each. A reason may continue after the given text."""
	return {
		"Sales Channel is disabled": (
			_("Sales Channel is disabled"),
			_("Turn off Disabled in the Sales Channel."),
		),
		"No active languages": (
			_("No active languages"),
			_("Turn on at least one language in the Sales Channel or in Sales Channels Settings."),
		),
		"Item is disabled or missing": (
			_("Item is disabled or missing"),
			_("Enable the Item, or remove it from the channel."),
		),
		"Item Content is missing": (
			_("Item Content is missing"),
			_("Create Item Content with a name, description and photos for these Items."),
		),
		"Missing translation": (
			_("Missing translation"),
			_("Fill in the name and description in the listed languages in Item Content."),
		),
		"No export images": (
			_("No export images"),
			_("Add at least one photo to Item Content."),
		),
		"Selling or recommended price is missing": (
			_("Selling or recommended price is missing"),
			_("Add Item Prices to both price lists of the channel and check their validity dates."),
		),
		"Empty content for": (
			_("Empty content for"),
			_("Fill in the name and description in Item Content for this language."),
		),
		"Image files are missing": (
			_("Image files are missing"),
			_("The photo files are gone from the ERPNext server. Attach the photos to the Items again."),
		),
	}


def translate_skip_reason(reason):
	for prefix, (label, _advice) in _skip_reasons().items():
		if reason.startswith(prefix):
			return label + reason[len(prefix) :]
	return reason


def skip_advice(skipped):
	reasons = [row.get("reason") or "" for row in skipped or []]
	hints = [
		f"{label}: {advice}"
		for prefix, (label, advice) in _skip_reasons().items()
		if any(reason.startswith(prefix) for reason in reasons)
	]
	return "\n".join([_("How to fix:"), *(f"• {hint}" for hint in hints)]) if hints else ""
