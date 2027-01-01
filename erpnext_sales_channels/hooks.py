app_name = "erpnext_sales_channels"
app_title = "ERPNext Sales Channels"
app_publisher = "Evgheni Nemerenco"
app_description = "Manage sales channels in ERPNext v15, such as websites and marketplaces, and keep their Item data in sync with ERPNext."
app_email = "evgheni.nemerenco@gmail.com"
app_license = "mit"

# Apps
# ------------------

required_apps = ["erpnext"]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "erpnext_sales_channels",
# 		"logo": "/assets/erpnext_sales_channels/logo.png",
# 		"title": "ERPNext Sales Channels",
# 		"route": "/erpnext_sales_channels",
# 		"has_permission": "erpnext_sales_channels.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
app_include_css = [
	"/assets/erpnext_sales_channels/css/content_tabs.css?v=7",
	"/assets/erpnext_sales_channels/css/export_progress.css?v=1",
]
app_include_js = [
	"/assets/erpnext_sales_channels/js/content_tabs.js?v=13",
	"/assets/erpnext_sales_channels/js/image_list.js?v=3",
	"/assets/erpnext_sales_channels/js/export_progress.js?v=4",
]

# include js, css files in header of web template
# web_include_css = "/assets/erpnext_sales_channels/css/erpnext_sales_channels.css"
# web_include_js = "/assets/erpnext_sales_channels/js/erpnext_sales_channels.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "erpnext_sales_channels/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "erpnext_sales_channels/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "erpnext_sales_channels.utils.jinja_methods",
# 	"filters": "erpnext_sales_channels.utils.jinja_filters"
# }

# Installation
# ------------

before_install = "erpnext_sales_channels.install.before_install"
after_install = "erpnext_sales_channels.install.after_install"
after_migrate = "erpnext_sales_channels.install.after_migrate"

# Uninstallation
# ------------

# before_uninstall = "erpnext_sales_channels.uninstall.before_uninstall"
# after_uninstall = "erpnext_sales_channels.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "erpnext_sales_channels.utils.before_app_install"
# after_app_install = "erpnext_sales_channels.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "erpnext_sales_channels.utils.before_app_uninstall"
# after_app_uninstall = "erpnext_sales_channels.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "erpnext_sales_channels.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"Item": {
		"on_update": "erpnext_sales_channels.sales_channels.item_image.sync_from_item",
	},
	"Sales Channel": {
		"on_update": "erpnext_sales_channels.sales_channels.item_image.sync_from_sales_channel",
	},
}

# Scheduled Tasks
# ---------------

scheduler_events = {
	"hourly": [
		"erpnext_sales_channels.sales_channels.export.runner.run_due_exports",
	],
}

doctype_js = {
	"Item": "public/js/item.js",
}

fixtures = [
	{
		"doctype": "List View Settings",
		"filters": [["name", "in", ["Sales Channel", "Sales Channel Export", "Item Content", "Sales Channel Item"]]],
	},
]

# Testing
# -------

# before_tests = "erpnext_sales_channels.install.before_tests"

# Overriding Methods
# ------------------------------
#
override_whitelisted_methods = {
	"frappe.integrations.google_oauth.callback": "erpnext_sales_channels.sales_channels.export.google_callback.callback",
}
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "erpnext_sales_channels.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["erpnext_sales_channels.utils.before_request"]
# after_request = ["erpnext_sales_channels.utils.after_request"]

# Job Events
# ----------
# before_job = ["erpnext_sales_channels.utils.before_job"]
# after_job = ["erpnext_sales_channels.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"erpnext_sales_channels.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []
