# ERPNext Sales Channels

Version **1.4**. App for ERPNext v15.

This app keeps a product catalog for websites, marketplaces, and other sales channels. ERPNext still holds the operational Item data: code, stock name, accounting description, prices, and stock. Storefront name, description, and photos are filled in separately. The finished catalog can be sent by email, uploaded to FTP, or saved to Google Drive.

Desk workspace: **Sales Channels**.

The interface is available in English, Russian, and Romanian, and follows the language of the ERPNext user. Catalog languages are set separately, see [Languages](#languages).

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
- **FTP** uploads the file to a server. Turn on **Include Images** to upload photos too.
- **Google Drive** uploads the file to the folder set in **Google Drive Folder**: paste the folder link or ID. Enable **Google Settings**, save the export, then click **Authorize Google Drive Access**. Turn on **Include Images** to upload photos too.

### Images folder

Channels usually show the same Item photos in a different order or number, so all exports can use one images folder. Set it once in **Sales Channels Settings**, section **Shared Images Folder**:

- **FTP Images Path**: path from the FTP user's root folder, not from **Remote Path**
- **Google Drive Images Folder**: folder link or ID

FTP and Google Drive exports use their own server and access, so a shared folder saves space only for exports that use the same FTP server and user, or the same Google Drive folder.

**Use Shared Images Folder** is on by default in the export. Turn it off to set a separate folder for that export. If **Include Images** is on and no folder is set, the export cannot be saved or run.

A photo keeps the name of its source file and is uploaded once. Only missing photos and photos whose content has changed are uploaded. Photos that are no longer used are not deleted, because another channel may still need them.

The catalog contains full links to the photos:

- FTP: `ftp://ftp.example.com/shared/images/INV00077.jpg`. The link has no user name or password, so the partner needs their own access to the server. Browsers no longer open `ftp://` links.
- Google Drive: `https://drive.google.com/uc?export=download&id=<file ID>`. The images folder is opened for viewing to anyone with the link, so keep only photos in it.

For **Email** exports, choose what the photo links point to in **Images**:

- **ERPNext File Link** (default): the photo file on the ERPNext site. Nothing is uploaded.
- **Shared Google Drive Folder**: photos are uploaded to the shared folder, and the catalog links to them. This option appears when **Google Drive Images Folder** is set and access is granted with **Authorize Google Drive Access** in **Sales Channels Settings**. The Google account must be able to edit and share that folder.

When an export uploads photos, the catalog links only to uploaded photos. If a photo file is missing on the ERPNext disk, the photo is left out of the catalog and listed in the export report. If an Item has no other photos, the Item is skipped.

For FTP and Google Drive, **Overwrite Existing File** is on by default. The catalog file already on the host is replaced. If the option is off, a new file is created and the UTC timestamp `YYYYMMDDHHIISS` is added to the file name.

File formats: **JSON**, **XML**, **Excel**.

Schedule:

- **Manual**: run only by hand
- **Daily**: every day at the selected hour
- **Weekly**: on the selected weekday and hour

The scheduler checks due exports every hour and uses the hour from **Time**. The same export does not run twice in the same hour.

A scheduled run must finish within 5 minutes, together with the other exports due in that hour. The first upload of many photos can take longer, so start it with **Export Now**, which has a limit of 4 hours. Later runs upload only new and changed photos.

### Export progress and result

**Export Now** runs in the background and opens a **Catalog Export** window with a progress bar, the percent completed, and these counters:

- Items processed
- data files exported
- image files exported, if the export uploads photos. Photos that are already in the folder count as exported.

Closing the window does not stop the export. If the export is already running, **Export Now** shows its progress instead of starting another one.

When the export ends, a message shows the number of exported and skipped Items. If the export fails, the message says what went wrong and what to check. The same text is saved in **Last Error**.

A background worker for the `long` queue must be running. Progress arrives through the Frappe `socketio` service. Without it, the window is updated every 5 seconds.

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
- the export uploads photos, and none of the Item's photo files exist on the ERPNext disk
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

## Updating

```bash
cd $PATH_TO_YOUR_BENCH
bench update --pull --apps erpnext_sales_channels
bench --site <site> migrate
bench --site <site> clear-cache
bench restart
```

On a development setup, restart `bench start` instead of running `bench restart`. Then reload the page in the browser.

After updating from version 1.2, FTP exports with photos keep using their current `images` folder. Google Drive exports with photos need **Google Drive Images Folder** or the shared folder to be set by hand.

In version 1.3 and earlier, Google Drive exports had **Folder Name**, and the folder was found or created by that name. Exports that have already run keep their folder. Exports that have never run need **Google Drive Folder** to be set by hand.

## License

MIT
