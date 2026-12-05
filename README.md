# Google Shopping

Publishes the catalog to Google Merchant Center (free listings and Shopping ads) as a scheduled-fetch XML feed. The core is untouched.

## Setup
1. Open **Google Shopping** in the back office and copy the feed URL (it carries a private key derived from the application secret).
2. In Merchant Center: Products > Feeds > add a primary feed, scheduled fetch, paste the URL, daily.
3. Shipping: list the countries in the plugin settings (e.g. `IT, DE, FR`) and every item carries the cost your store would charge for it (tiers and free-shipping threshold included). Left empty, set shipping in Merchant Center instead.
4. Tax: nothing to send. In the EU prices include VAT and Google reads them as they are; the `tax` attribute is only for the US and India.
5. Category: set a default in the plugin settings and, optionally, a **Google product category** per product in the product editor (section *Plugin fields*). The product value wins.

## What is sent
One item per active variant: title, plain-text description, link, images, availability, price and sale price (store discounts applied), brand, GTIN (only when the barcode has a valid check digit), MPN (the SKU), `identifier_exists=no` when it has neither, category and group id. Variants without an image or a price are left out and listed on the plugin page.

## Tests
`pytest app/plugins/google_shopping/tests`
