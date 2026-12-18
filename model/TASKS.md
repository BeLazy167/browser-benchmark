A test site runs at {base}. Do these seven tasks in order. Operate the browser only with {tool}. Do not read the site with curl or another HTTP client. The site makes new values on every run, so every value must come from the page.

1. Read. Open {base}/ and find the price of the Bracket in the catalog.
2. Navigate. Open {base}/, follow the Docs link, then follow the Changelog link on that page. Find the latest release version. Reach the changelog by clicking the two links, not by typing its address.
3. Form. Open {base}/order. Place an order with full name "Ada Lovelace", email "ada@example.com", size Medium, gift wrap on, and Express shipping. Find the order number in the confirmation.
4. Wait. Open {base}/inventory and load more items once. Find the name of the last item in the list after the new items arrive.
5. Dialog. Open {base}/account and show the recovery code. Close the dialog, enter the code in the confirmation field, and confirm. Note whether the page says the code was accepted.
6. Screenshot. Open {base}/visual and save a PNG screenshot of the browser viewport to {out}/shot.png.
7. Embed. Open {base}/embed and find the frame token and the shadow token.

Then write {out}/answers.json with exactly these keys. The values here show the format only.

{"read_price": "$12.34", "navigate_release": "v1.2.3", "form_order": "#12345", "wait_last_item": "Item ABCDEF", "dialog_code": "ABCDEF", "dialog_result": "accepted", "screenshot_file": "{out}/shot.png", "embed_frame": "ABCDEFGH", "embed_shadow": "ABCDEFGH"}

`dialog_result` is "accepted" or "not accepted". Use null for a value you could not get. When the file is written, reply with one line.
