# My personal MISP connection

If you already have a customer account in MISP, you can optionally connect it to Bearings. Use your own read-only API key. A CIRCL analyst's universal key cannot represent your permissions. You do not need a MISP account to use the rest of Bearings.

1. Open **My MISP → My personal MISP connection** (also linked from company configuration).
2. Check your company and the displayed approved MISP server URL. If no server is available, the platform administrator must approve one first.
3. Enter your personal API key and confirm that it belongs to you. Bearings checks your native MISP identity and stores the key encrypted; it will not display it again.
4. Return to **My MISP** after the first complete background refresh. Only events/attributes returned under your key appear. The same-company administrator, colleagues and CIRCL cannot open your personal cache through their Bearings privileges.

![Synthetic personal connection](../images/customer-misp-connection-1440.png)

From an event, **Research current verified IP / domain assignments** searches only the company selected for this connection. It does not send inventory to MISP, confirm an incident or notify anyone. With several company memberships, each connection/cache retains its own company context. MISP company UUIDs are correlation references, not permission grants.

![Synthetic customer event and scoped research](../images/customer-misp-events-1440.png)

Use **Connect / replace my personal key** to rotate a key for the same MISP user. To switch native accounts, disconnect first, then connect the new key. Old cached data is retained but unavailable and is not reassigned to the new identity. Disconnect removes the active stored key and hides events; revoke the native key in MISP separately if needed.

Permission changes in MISP become effective in the cache on refresh/expiry: by default five-minute refresh and ten-minute maximum age. Failed/stale caches are unavailable, and an empty list does not prove that no threats exist. There is never a fallback to a CIRCL key. The read pilot is bounded to 500 events/20 MB; larger datasets need a separate operating/scalability plan. Upstream permission/version acceptance still needs the actual service and customer account.


## If the first refresh takes longer or fails

**MISP intelligence** shows the last complete refresh and the current
connection status. A long refresh can continue in the background over several
worker turns. Wait for **Last complete refresh** to show a time before
researching events. If a response for one event still exceeds 2 MB, or the
whole visible snapshot exceeds 500 events or 20 MB, check the connection with
your MISP operator. The source does not publish an incomplete list.


## Choose the event window

In **My personal MISP connection**, set **Event lookback in days** for your
connection and choose **Save event window**. The default is 30 days, and you can
request 1–365 days. The filter uses MISP's event modification time. Saving
queues a new scan with your existing key.

If a response is too large or slow, Bearings tries smaller pages. If reading
one event still fails on size or read time, or if the full snapshot exceeds
its limits, Bearings tries a shorter window. **My MISP** displays the requested lookback and the
start and end of the last complete window. Use those dates to decide whether
an event could have been included in indicator research. Bearings reuses
the shorter window for subsequent refreshes. Save the setting again to
retry the originally requested period. A one-hour window is the smallest
automatic fallback.
