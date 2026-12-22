# Demo walkthrough

About eight minutes, using the local demo. Say at the start that the company and data are fictional and that the cloud version is code, not a live deployment.

1. **Leadership view (2 min).** Sign in as *Logan Leadership*. Start with revenue, target achievement and the monthly trend. Point to Brazil and the United Kingdom, which are falling.
2. **Find the problem (1 min).** In **Sales analytics**, show the distributors flagged as underperforming. Each is compared with its own market, so a weak market is not blamed on its distributor.
3. **Pricing errors (1 min).** In **Product analytics**, show *Unusual invoice prices*: six products invoiced about 38% below list. These were planted in the data, and the rule finds exactly those six.
4. **Assistant (2 min).** Ask *Which distributors are underperforming?* Open the entry under **Sources** to show the query behind the answer. If offline mode is showing, say so: the wording is a template until a Claude credential is set.
5. **Report (30 s).** Create the weekly report and download the Excel file.
6. **Permissions (1 min).** Sign in as *Morgan Manager*. Only Germany and the UK appear, margin is gone, and opening `/admin` is refused. The API refuses too, not just the menu.
7. **Data quality (30 s).** Sign in as *Ari Analyst* and open **Pipeline monitoring**. Select the first run: 206,013 rows received, 1,050 refused with reasons, 803 duplicates removed, nine checks passed.
