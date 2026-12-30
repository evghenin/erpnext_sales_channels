# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

from erpnext_sales_channels.sales_channels.export.connectors.email import EmailConnector
from erpnext_sales_channels.sales_channels.export.connectors.ftp import FTPConnector
from erpnext_sales_channels.sales_channels.export.connectors.google_drive import GoogleDriveConnector

CONNECTORS = {
	"Email": EmailConnector,
	"FTP": FTPConnector,
	"Google Drive": GoogleDriveConnector,
}


def get_connector(export_method):
	connector = CONNECTORS.get(export_method)
	if not connector:
		raise ValueError(export_method)
	return connector()
