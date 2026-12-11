# Requirement (Masala Box Tiffin Service, Pune - fictional)
Orders arrive as plain-text emails (one file per email in `emails/`).
Script: `python extract.py <emails_dir> <orders.csv>`
Output columns: `order_id,customer,item,qty` - one row per item line, sorted by order_id.
An email can contain several `Item:` / `Qty:` pairs. Ignore emails with no Order ID.
