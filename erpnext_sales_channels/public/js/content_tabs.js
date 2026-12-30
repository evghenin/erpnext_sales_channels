frappe.provide("erpnext_sales_channels.content_tabs");

erpnext_sales_channels.content_tabs.keep_single_cover = function (frm, table_field, cdn) {
	const row = (frm.doc[table_field] || []).find((item) => item.name === cdn);
	if (!row || !is_checked(row.is_cover)) {
		return;
	}

	(frm.doc[table_field] || []).forEach((item) => {
		if (item.name !== cdn) {
			item.is_cover = 0;
		}
	});
	frm.refresh_field(table_field);
};

erpnext_sales_channels.content_tabs.set_item_image_options = async function (frm, table_field, item_code) {
	const grid = frm.fields_dict[table_field]?.grid;
	if (!grid) {
		return;
	}

	let options = "";
	if (item_code) {
		const response = await frappe.call({
			method: "erpnext_sales_channels.sales_channels.content.get_item_image_options",
			args: { item_code },
		});
		options = (response.message || []).map((row) => row.file_url).join("\n");
	}

	grid.update_docfield_property("image", "options", options);
	set_image_link_formatter(frm, table_field);
	grid.refresh();
};

erpnext_sales_channels.content_tabs.sync_channel_images = async function (frm, from_toggle) {
	const use_default = is_checked(frm.doc.use_default_images);
	frm.set_df_property("content_images", "read_only", use_default ? 1 : 0);
	set_image_link_formatter(frm, "content_images");

	if (!use_default) {
		if (from_toggle && !(frm.doc.content_images || []).length) {
			const defaults = frm._default_content || (await get_default_content(frm.doc.item_code));
			frm._default_content = defaults;
			(defaults.images || []).forEach((row) => {
				frm.add_child("content_images", {
					image: row.image,
					is_cover: row.is_cover ? 1 : 0,
				});
			});
		}
		frm.refresh_field("content_images");
		return;
	}

	const defaults = frm._default_content || (await get_default_content(frm.doc.item_code));
	frm._default_content = defaults;
	const was_dirty = frm.is_dirty();
	frm.doc.content_images = [];
	(defaults.images || []).forEach((row) => {
		const child = frappe.model.add_child(frm.doc, "Sales Channel Item Image", "content_images");
		child.image = row.image;
		child.is_cover = row.is_cover ? 1 : 0;
	});
	frm.refresh_field("content_images");

	if (!from_toggle && !was_dirty) {
		frm.doc.__unsaved = 0;
		frm.toolbar?.set_indicator();
	}
};

erpnext_sales_channels.content_tabs.render_item_content = async function (frm) {
	const languages = await get_languages();
	const defaults = {};
	render_content(frm, "translations", languages, defaults, false);
	frm._content_tab_sync = () => sync_table(frm, "translations", languages, false);
	hide_table_label(frm, "images");
	set_image_link_formatter(frm, "images");
	frm.fields_dict.images?.grid?.refresh();
};

erpnext_sales_channels.content_tabs.render_channel_item = async function (frm) {
	const defaults = await get_default_content(frm.doc.item_code);
	frm._default_content = defaults;
	hide_table_label(frm, "content_images");
	await erpnext_sales_channels.content_tabs.sync_channel_images(frm);

	if (!frm.doc.sales_channel) {
		return;
	}

	const languages = await get_languages(frm.doc.sales_channel);
	render_content(frm, "content_translations", languages, defaults.translations, true);
	frm._content_tab_sync = () => sync_table(frm, "content_translations", languages, true);
};

function get_languages(sales_channel) {
	return frappe
		.call({
			method: "erpnext_sales_channels.sales_channels.languages.get_active_languages",
			args: { sales_channel: sales_channel || null },
		})
		.then((r) => r.message || []);
}

async function get_default_content(item_code) {
	if (!item_code || !(await frappe.db.exists("Item Content", item_code))) {
		return { translations: {}, images: [] };
	}

	const doc = await frappe.db.get_doc("Item Content", item_code);
	const translations = {};
	(doc.translations || []).forEach((row) => {
		translations[row.language] = row;
	});
	return { translations, images: doc.images || [] };
}

function render_content(frm, table_field, languages, defaults, inherited) {
	const language_codes = languages.map(language_code);
	const rows = {};
	(frm.doc[table_field] || []).forEach((row) => {
		rows[row.language] = row;
	});

	frm._content_language = language_codes[0] || null;
	render_language_tabs(frm, languages);
	render_name_panels(frm, language_codes, rows, defaults, inherited);
	render_description_panels(frm, language_codes, rows, defaults, inherited);
	bind_content_events(frm, defaults, inherited);
	show_language(frm, frm._content_language);
}

function render_language_tabs(frm, languages) {
	const wrapper = frm.fields_dict.content_html?.$wrapper;
	if (!wrapper) {
		return;
	}

	hide_html_label(frm, "content_html");

	if (!languages.length) {
		wrapper.html(`<div class="text-muted">${__("Add active languages first.")}</div>`);
		return;
	}

	const tabs = languages
		.map((language, index) => {
			const code = language_code(language);
			const label = language_label(language);
			return `<button type="button" class="btn btn-sm ${index === 0 ? "btn-primary" : "btn-default"} language-tab" data-language="${frappe.utils.escape_html(code)}">${frappe.utils.escape_html(label)}</button>`;
		})
		.join(" ");

	wrapper.html(`<div class="sales-channel-content"><div class="btn-group">${tabs}</div></div>`);
}

function render_name_panels(frm, language_codes, rows, defaults, inherited) {
	const wrapper = frm.fields_dict.name_html?.$wrapper;
	if (!wrapper) {
		return;
	}

	hide_html_label(frm, "name_html");
	wrapper.html(
		language_codes
			.map((language) => {
				const row = rows[language] || {};
				const fallback = defaults[language] || {};
				const name_from_default = inherited ? is_checked(row.use_default_item_name ?? 1) : 0;
				return `
					<div class="language-panel" data-language="${frappe.utils.escape_html(language)}">
						${inherited ? checkbox("use_default_item_name", language, name_from_default, __("Use Name from Item Content")) : ""}
						<div class="item-name-field" data-language="${frappe.utils.escape_html(language)}"></div>
					</div>`;
			})
			.join("")
	);

	language_codes.forEach((language) => {
		const row = rows[language] || {};
		const fallback = defaults[language] || {};
		const name_from_default = inherited ? is_checked(row.use_default_item_name ?? 1) : 0;
		const item_name = name_from_default ? fallback.item_name || "" : row.item_name || "";
		make_unlabeled_control(
			wrapper.find(`.item-name-field[data-language="${css_escape(language)}"]`),
			{
				fieldtype: "Data",
				fieldname: `item_name_${language}`,
				label: __("Name"),
				read_only: name_from_default,
			},
			item_name
		);
	});
}

function render_description_panels(frm, language_codes, rows, defaults, inherited) {
	const wrapper = frm.fields_dict.description_html?.$wrapper;
	if (!wrapper) {
		return;
	}

	hide_html_label(frm, "description_html");
	wrapper.html(
		language_codes
			.map((language) => {
				const row = rows[language] || {};
				const description_from_default = inherited ? is_checked(row.use_default_description ?? 1) : 0;
				return `
					<div class="language-panel" data-language="${frappe.utils.escape_html(language)}">
						${inherited ? checkbox("use_default_description", language, description_from_default, __("Use Description from Item Content")) : ""}
						<div class="description-editor" data-language="${frappe.utils.escape_html(language)}"></div>
					</div>`;
			})
			.join("")
	);

	language_codes.forEach((language) => {
		const row = rows[language] || {};
		const fallback = defaults[language] || {};
		const description_from_default = inherited ? is_checked(row.use_default_description ?? 1) : 0;
		const description = description_from_default ? fallback.description || "" : row.description || "";
		make_unlabeled_control(
			wrapper.find(`.description-editor[data-language="${css_escape(language)}"]`),
			{
				fieldtype: "Text Editor",
				fieldname: `description_${language}`,
				label: __("Description"),
				read_only: description_from_default,
			},
			description
		);
	});
}

function bind_content_events(frm, defaults, inherited) {
	const root = frm.$wrapper;
	root.find(".language-tab").off("click.content-tabs").on("click.content-tabs", function () {
		show_language(frm, $(this).data("language"));
	});

	root.find(".item-name-field, .inherit-check").off("change.content-tabs input.content-tabs").on(
		"change.content-tabs input.content-tabs",
		() => frm.dirty()
	);
	root.find(".description-editor").off("change.content-tabs keyup.content-tabs").on(
		"change.content-tabs keyup.content-tabs",
		() => frm.dirty()
	);

	if (!inherited) {
		return;
	}

	root.find(".inherit-check").off("change.inherit").on("change.inherit", function () {
		const language = $(this).data("language");
		const field = $(this).data("field");
		const checked = $(this).is(":checked");
		const fallback = defaults[language] || {};

		if (field === "use_default_item_name") {
			const control = name_panel(frm, language).find(".item-name-field").data("control");
			if (!control) {
				return;
			}
			control.df.read_only = checked;
			control.refresh();
			control.set_value(fallback.item_name || "");
		}

		if (field === "use_default_description") {
			const control = description_panel(frm, language).find(".description-editor").data("control");
			if (!control) {
				return;
			}
			control.df.read_only = checked;
			control.refresh();
			control.set_value(fallback.description || "");
		}
	});
}

function show_language(frm, language) {
	if (!language) {
		return;
	}

	frm._content_language = language;
	frm.$wrapper.find(".language-tab").removeClass("btn-primary").addClass("btn-default");
	frm.$wrapper.find(`.language-tab[data-language="${css_escape(language)}"]`).removeClass("btn-default").addClass("btn-primary");
	frm.$wrapper.find(".language-panel").hide();
	frm.$wrapper.find(`.language-panel[data-language="${css_escape(language)}"]`).show();
}

function sync_table(frm, table_field, languages, inherited) {
	const existing = {};
	(frm.doc[table_field] || []).forEach((row) => {
		existing[row.language] = row;
	});

	frm.clear_table(table_field);
	const language_codes = languages.map(language_code);
	const active = new Set(language_codes);
	language_codes.forEach((language) => {
		const previous = existing[language] || {};
		const values = { language };
		const name_control = name_panel(frm, language).find(".item-name-field").data("control");
		const description_control = description_panel(frm, language).find(".description-editor").data("control");

		if (inherited) {
			values.use_default_item_name = name_panel(frm, language)
				.find('[data-field="use_default_item_name"]')
				.is(":checked")
				? 1
				: 0;
			values.use_default_description = description_panel(frm, language)
				.find('[data-field="use_default_description"]')
				.is(":checked")
				? 1
				: 0;
			values.item_name = values.use_default_item_name ? "" : name_control ? name_control.get_value() : "";
			values.description = values.use_default_description
				? ""
				: description_control
					? description_control.get_value()
					: "";
		} else {
			values.item_name = name_control ? name_control.get_value() : previous.item_name || "";
			values.description = description_control ? description_control.get_value() : previous.description || "";
		}

		frm.add_child(table_field, values);
	});

	Object.keys(existing).forEach((language) => {
		if (active.has(language)) {
			return;
		}

		const previous = existing[language];
		const values = {
			language: previous.language,
			item_name: previous.item_name,
			description: previous.description,
		};
		if (inherited) {
			values.use_default_item_name = previous.use_default_item_name;
			values.use_default_description = previous.use_default_description;
		}
		frm.add_child(table_field, values);
	});
}

function name_panel(frm, language) {
	return frm.fields_dict.name_html.$wrapper.find(`.language-panel[data-language="${css_escape(language)}"]`);
}

function description_panel(frm, language) {
	return frm.fields_dict.description_html.$wrapper.find(
		`.language-panel[data-language="${css_escape(language)}"]`
	);
}

function make_unlabeled_control(parent, df, value) {
	const control = frappe.ui.form.make_control({
		parent,
		df,
		render_input: true,
	});
	control.set_value(value);
	control.$wrapper.find(".clearfix").hide();
	parent.data("control", control);
	return control;
}

function set_image_link_formatter(frm, table_field) {
	const grid = frm.fields_dict[table_field]?.grid;
	if (!grid) {
		return;
	}

	const formatter = (value) => format_image_url(value);
	const fields = [
		grid.get_docfield("image"),
		(grid.docfields || []).find((df) => df.fieldname === "image"),
		frappe.meta.get_docfield(grid.doctype, "image"),
		frm.docname ? frappe.meta.get_docfield(grid.doctype, "image", frm.docname) : null,
		frappe.meta.docfield_map?.[grid.doctype]?.image,
	];

	fields.forEach((df) => {
		if (df) {
			df.formatter = formatter;
		}
	});
}

function format_image_url(value) {
	if (!value) {
		return "";
	}

	const url = full_image_url(value);
	const safe_url = frappe.utils.escape_html(url);
	return `<a class="image-url-link" href="${safe_url}" target="_blank" rel="noopener noreferrer" onclick="event.stopPropagation()">${safe_url}</a>`;
}

function full_image_url(value) {
	if (/^https?:\/\//i.test(value)) {
		return value;
	}

	if (frappe.urllib?.get_full_url) {
		return frappe.urllib.get_full_url(value);
	}

	return window.location.origin + (value.startsWith("/") ? value : `/${value}`);
}

function hide_table_label(frm, fieldname) {
	const field = frm.fields_dict[fieldname];
	if (!field) {
		return;
	}
	field.$wrapper.find(".control-label").addClass("hide");
}

function hide_html_label(frm, fieldname) {
	const field = frm.fields_dict[fieldname];
	if (!field) {
		return;
	}
	field.$wrapper.find(".control-label").addClass("hide");
}

function checkbox(field, language, checked, label) {
	return `
		<div class="form-group frappe-control input-max-width" data-fieldtype="Check">
			<div class="checkbox">
				<label>
					<span class="input-area">
						<input type="checkbox" class="input-with-feedback inherit-check" data-field="${field}" data-language="${frappe.utils.escape_html(language)}" ${checked ? "checked" : ""}>
					</span>
					<span class="label-area">${label}</span>
				</label>
			</div>
		</div>`;
}

function language_code(language) {
	return typeof language === "string" ? language : language.language;
}

function language_label(language) {
	if (typeof language === "string") {
		return language;
	}
	return language.language_name || language.language;
}

function css_escape(value) {
	return String(value).replace(/"/g, '\\"');
}

function is_checked(value) {
	return parseInt(value, 10) ? 1 : 0;
}
