# Power BI Desktop

Use the entire project folder on Windows. The [Power BI project](../powerbi/Atlas.pbip) includes report definitions, theme, relationships, DAX and Power Query. The CSVs are outside the model. The report needs a local refresh.

1. From the repository root run `python powerbi/prepare.py`. It copies the project to the ignored `.local/powerbi` directory and sets DataFolder to the absolute path of this checkout's data directory. It leaves existing prepared work intact.
2. In Power BI Desktop open `.local/powerbi/Atlas.pbip` with project and enhanced report support enabled. Select **Refresh**. If the folder moved, use **Transform data → Edit parameters → DataFolder** to set the directory containing daily.csv and catalog.csv. Alternatively open the tracked project and change the placeholder DataFolder manually. Keep local edits outside source control.
3. **Supply watch** should show four at-risk products and a combined shortfall of 306 units to lead time on the unfiltered demo. SPF fluid contributes 198 of these units. Stock belongs to the product pool across channels. This page uses up to 28 trailing calendar days.
4. **Channel economics** should reconcile to 89,321 dispatched units, ₹33,933,565 net sales and ₹4,945,518 after variable costs and ads across all records.
5. If useful, save a local PBIX copy after refresh. Keep both source CSVs in the same currency. Demo formatting assumes INR.

The repository includes 18 measures and 18 visuals on two pages. Artifact checks cover references and JSON structure. Desktop visual placement, refresh, and actual DAX execution require Power BI Desktop verification. The interactive simulator is a separate React application.
