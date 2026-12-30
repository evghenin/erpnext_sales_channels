# ERPNext Sales Channels

Version **1.2**. App for ERPNext v15.

This app keeps a product catalog for websites, marketplaces, and other sales channels. ERPNext still holds the operational Item data: code, stock name, accounting description, prices, and stock. Storefront name, description, and photos are filled in separately. The finished catalog can be sent by email, uploaded to FTP, or saved to Google Drive.

Desk workspace: **Sales Channels**.

## Getting started

1. Open **Sales Channels Settings** and add the catalog languages, for example `ro`, `ru`, `en`.
2. Create a **Sales Channel**: company, selling price list, recommended price list, warehouses, channel languages, and description format.
3. For each Item, fill in **Item Content**: name and description in the catalog languages, and photos from that Item's attachments.
4. Add the Item to the channel as a **Sales Channel Item**. If needed, adjust the content for that channel only.
5. Create a **Sales Channel Export**: delivery method, file format, and schedule.
6. Run the export with **Export Now**, or with **Actions → Export Now** on the channel form.

## Languages

The global language list is set in **Sales Channels Settings**. **Disabled** hides a language on content cards and in the export. Saved text is kept.

On the channel, open the **Details** tab, **Catalog** section, **Languages** table, and choose the languages for that channel. A channel can use only part of the global list. If a channel language is disabled or removed, the saved texts stay and appear again when the language is turned back on.

Removing a language from the global settings asks for confirmation if the language is already used on a channel or has saved content. After confirmation, translations for that language are deleted.

## Sales channel

A **Sales Channel** is one storefront or marketplace.

Required fields:

- channel name
- company
- selling price list and recommended price list
- warehouses used for stock
- catalog languages

You can also set the channel type, website, customer, sales partner, weight UOM, and description format: **HTML** or **Plain Text**.

Catalog stock is the sum, over the enabled channel warehouses, of actual quantity minus reserved quantity, never below zero. An Item with zero stock stays in the file.

If **Requires Barcode** is on, the channel Item must have a barcode selected from the Item card.

A disabled channel is not exported.

## Item content

The name, description, and image on the **Item** card itself are not used for the storefront. Storefront content is stored in **Item Content**.

One **Item Content** card belongs to one Item, including each variant separately. Open it from the **Item Content** list, or with the **Item Content** button on the Item form.

On the card:

- fill in the name and description for each active language
- edit the description as HTML
- in **Images**, choose only public images attached to that Item
- open a photo from the full image URL shown in the table
- mark one photo as **Cover**. If no cover is selected, the first table row becomes the cover on save

An Item without **Item Content** is left out of the catalog.

## Channel item

**Sales Channel Item** links an Item to a channel. The form shows prices from the channel price lists, weight in the channel UOM, category, color, and barcode.

Category and color are free text on the channel card. There is no separate category master.

Use the **Content** tab when this channel needs a different name, description, or photos from the default card. These inheritance flags are on by default:

- **Use Name from Item Content**
- **Use Description from Item Content**
- **Use Images from Item Content**

While a flag is on, the channel uses the value from **Item Content**. Default photos stay visible in the Images table and cannot be edited. Unchecking the flag copies the current value onto the channel card so it can be edited. Checking the flag again clears the channel value. Each photo row shows the full image URL as a link.

## Catalog export

**Sales Channel Export** sets where the catalog goes and in which format. A channel can have several exports, or none.

Delivery methods:

- **Email** sends the file through ERPNext outgoing mail. A default outgoing Email Account is required.
- **FTP** uploads the file to a server. Photos can also be uploaded to an `images` folder.
- **Google Drive** uploads the file to a Google Drive folder. Enable **Google Settings**, save the export, then click **Authorize Google Drive Access**. Photos can also be placed next to the file, in an `images` folder.

For FTP and Google Drive, **Overwrite Existing File** is on by default. The catalog file already on the host is replaced. If the option is off, a new file is created and the UTC timestamp `YYYYMMDDHHIISS` is added to the file name.

File formats: **JSON**, **XML**, **Excel**.

Schedule:

- **Manual**: run only by hand
- **Daily**: every day at the selected hour
- **Weekly**: on the selected weekday and hour

The scheduler checks due exports every hour and uses the hour from **Time**. The same export does not run twice in the same hour.

The catalog file is not stored in ERPNext. After a run, the export form keeps the status, time, exported and skipped item counts, and a report. The report starts with skipped items grouped by reason, then lists each skipped item on its own line with the item code and the reason.

If the catalog has no items, the file is not sent or uploaded. The export is marked **Failed**, and the reason is written to the report.

Every file includes `generated_at`, the file creation date and time in a universal format with timezone, for example `2026-12-30T12:08:13+02:00`.

## What goes into the file

Only Items that pass the checks are exported. Each Item in the file has the code, barcode, brand, UOM, category, color, both prices with currency, stock, weight, photos, and texts in the channel languages.

Photos are ordered with the cover first, then the remaining photos in the card table order. The file has no separate cover field.

The `description` field follows the channel format: HTML or Plain Text. `description_text` is always the plain-text version. Numbered lists use `1.`, bullet lists use `•`, checklists use `◦` and `✓`, and quotes use `|`.

An Item is skipped if:

- the channel, the channel Item, or the Item itself is disabled
- there is no **Item Content** card
- a translation is missing, or the description is empty, for an active channel language
- the selling price or the recommended price is missing
- there is no photo for export
- the channel has no active languages

## Roles

- **Sales Channels Manager** sets up languages, channels, content, and exports.
- **Sales Channels User** fills in content and channel Item cards, and can only view exports.
- **Sales User** and **Sales Manager** can view channels and channel Items, without changing them.
- **System Manager** has full access.

## Installation

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch develop
bench --site <site> install-app erpnext_sales_channels
```

ERPNext v15 is required.

## License

MIT
