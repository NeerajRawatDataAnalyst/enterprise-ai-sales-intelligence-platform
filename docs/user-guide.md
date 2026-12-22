# User guide

All figures are synthetic. The company is fictional.

## Sign in

Choose **Sign in with Google** and use your company account. An administrator must add you first. In the local demo, choose one of the four demo users instead. The menu shows only what your role includes.

## Dashboards

| Page | Answers |
|---|---|
| Executive dashboard | How is the company doing? Which accounts need a conversation? |
| Sales analytics | Which markets and distributors are growing or falling? Did promotions help? |
| Account analytics | Who are the top, growing and declining accounts? Select one to see its trend |
| Product analytics | What sells, at what price and discount? Which prices look wrong? |

Filters sit in one row at the top. The default is the latest 12 complete months against the year before. The address changes with your filters, so you can bookmark a view. Every chart has a **Show table** button.

A dash means there is nothing to compare with, for example growth in the first year of data. [KPI definitions](data-model.md#kpi-definitions) explains each measure.

## AI assistant

Choose an agent, then an example or your own question:

- **Sales Intelligence:** Which market declined last quarter? Show the top 10 accounts by revenue. Which distributors are underperforming?
- **Pricing & Promotion:** Which products show unusual pricing? Which promotions performed best?
- **Automated Reporting:** Summarise the latest week. Which accounts need management attention?

Under each answer, a tick means every figure was found in the data, and a warning lists figures that were not. **Sources** shows each query, its filters and its results. The panel on the right lists the data the agent may use for your role. The assistant reports what happened; it does not know why, so treat suggested causes as things to check.

**Offline mode** means no Claude credential is set. Questions are then matched by keywords and answered from templates.

## Weekly report

Under **Automated Reporting**, choose **Create report for the latest week**. Read it on the page or download it as HTML, Excel or Markdown.

## Upload data

Under **Data upload**, add CSV or Excel files. Files with an unknown layout are refused with the reason. Choose **Run the pipeline now**, then follow it under **Pipeline monitoring**, which lists refused rows and why. Loading a file twice has no effect.

## Administration

Add people, choose their role, and limit them to certain markets if needed. Saving a change ends that person's open sessions. **Roles** shows what each role may do. The audit log shows sign-ins, refused access, assistant questions, tool calls and downloads. **Settings** shows how the platform is configured; it is read-only.
