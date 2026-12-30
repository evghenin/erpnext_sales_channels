frappe.listview_settings["Sales Channel Item"] = {
	hide_name_column: true,
	add_fields: ["item_code", "sales_channel", "sales_channel_name"],
	onload(listview) {
		erpnext_sales_channels.set_list_column_labels(listview, {
			item_code: __("Item ID"),
		});
	},
};

erpnext_sales_channels.patch_image_view_details(
	"Sales Channel Item",
	(item) => [item.item_code, item.sales_channel_name || item.sales_channel],
	["sales_channel_name"]
);
