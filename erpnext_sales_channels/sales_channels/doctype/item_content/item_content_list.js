frappe.listview_settings["Item Content"] = {
	hide_name_column: true,
	onload(listview) {
		erpnext_sales_channels.set_list_column_labels(listview, {
			item: __("Item ID"),
		});
	},
};

erpnext_sales_channels.patch_image_view_details("Item Content", (item) => [item.item]);
