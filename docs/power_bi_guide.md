# Build the same report in Power BI Desktop

This guide makes a report with the same numbers as the dashboard. It takes about 45 minutes the first time.

**What was checked:** Power BI is not installed on the computer that built this project, so the report was not clicked through. All values in the check table (part 4) and the F1 scores were calculated in Python from the same four files, and they are the same (see `tests/test_outputs.py`). The formula `Added up` is the same calculation as in the Excel file, but it was not tested in Power BI. Button names can be a little different in your version.

## Words
- **Fact table**: the long table with one row for each wafer.
- **Dimension table**: a short table that explains a code, for example defect 3 = Edge-Loc.
- **Relationship**: the line that connects two tables.
- **Measure**: a formula that calculates again for every filter. Power BI writes measures in a language called **DAX**.

## 1. Load the four files
1. Open Power BI Desktop. Choose **Home > Get data > Text/CSV**.
2. Open these files from `exports/powerbi/`, one after the other, and choose **Load**:

| File | One row is | Used for |
|---|---|---|
| `fact_predictions.csv` | one test wafer | all counts and scores |
| `dim_defect_type.csv` | one pattern | names and texts of the 9 patterns |
| `dim_lot.csv` | one lot | lot filter, order of the lots, share and limit of each lot |
| `dim_confidence_band.csv` | one confidence group | sure or unsure answers |

If the numbers look wrong after loading (for example 9737 and not 0.9737), your Windows uses a comma for decimals. Load again with **Transform data**, right-click the column `confidence`, and in `dim_lot.csv` the columns `defect_share`, `average_share` and `upper_limit`, then **Change type > Using locale > Decimal number > English (United States)**.

## 2. Connect the tables
Open **Model view**. Drag from the first field to the second field:

| From | To | Active? |
|---|---|---|
| `fact_predictions[answer_id]` | `dim_defect_type[defect_id]` | Yes, make this one first |
| `fact_predictions[label_id]` | `dim_defect_type[defect_id]` | No (dotted line). It is used only inside two measures |
| `fact_predictions[lot]` | `dim_lot[lot]` | Yes |
| `fact_predictions[band_id]` | `dim_confidence_band[band_id]` | Yes |

For every line, keep what Power BI suggests: **Cardinality** "Many to one", and **Cross filter direction** "Single".

Make one more small table for the names of the labels. Choose **Modeling > New table** and paste:
```dax
dim_label = SELECTCOLUMNS ( dim_defect_type, "label_id", dim_defect_type[defect_id], "label", dim_defect_type[defect_type] )
```
Then connect `fact_predictions[label_id]` to `dim_label[label_id]` (active). It is used only for the rows of the matrix in part 7.

Then set the order of names. In **Table view**, click the column `dim_confidence_band[band]`, then **Column tools > Sort by column > band_id**. Do the same for `dim_lot[lot]` with `lot_number`.

## 3. Add the measures
Click the table `fact_predictions`, choose **New measure**, and paste one measure at a time.

```dax
Wafers = COUNTROWS ( fact_predictions )
```
```dax
With a defect = CALCULATE ( [Wafers], KEEPFILTERS ( fact_predictions[answer_id] <> 0 ) )
```
```dax
Defect share = DIVIDE ( [With a defect], [Wafers] )
```
```dax
Need a check = SUM ( fact_predictions[needs_check] )
```
```dax
Same as label = DIVIDE ( SUM ( fact_predictions[is_right] ), [Wafers] )
```
```dax
Die yield = 1 - DIVIDE ( SUM ( fact_predictions[failed_dies] ), SUM ( fact_predictions[dies] ) )
```

The line of the Pareto chart. It adds all patterns that are as large as this one, or larger:
```dax
Added up =
VAR ThisOne = [With a defect]
VAR AllTypes = ADDCOLUMNS ( ALLSELECTED ( dim_defect_type[defect_type] ), "@n", [With a defect] )
RETURN DIVIDE ( SUMX ( FILTER ( AllTypes, [@n] >= ThisOne ), [@n] ), SUMX ( AllTypes, [@n] ) )
```

The numbers of the lots. They are already in `dim_lot.csv`, because the dashboard calculated them. So both always show the same:
```dax
Lot share = AVERAGE ( dim_lot[defect_share] )
```
```dax
Average share = AVERAGE ( dim_lot[average_share] )
```
```dax
Upper limit = AVERAGE ( dim_lot[upper_limit] )
```
```dax
Lots above the limit = SUM ( dim_lot[above_limit] )
```
With one lot on the axis, `Lot share` and `Upper limit` show the numbers of this lot. In `dim_lot.csv` **all** wafers of a lot count, also the ones without a label. In `fact_predictions.csv` there are only the test wafers, and they all have a label.

The column `in_chart` is 1 for lots with 10 or more wafers. It is 0 if the lot holds the same wafers as another lot (`repeat_of` says which one), so nothing counts twice.

The scores. `USERELATIONSHIP` switches to the dotted line for one calculation:
```dax
Wafers with this label =
CALCULATE ( [Wafers], USERELATIONSHIP ( fact_predictions[label_id], dim_defect_type[defect_id] ) )
```
```dax
F1 = DIVIDE ( 2 * SUM ( fact_predictions[is_right] ), [Wafers] + [Wafers with this label] )
```
```dax
Macro F1 = AVERAGEX ( ALL ( dim_defect_type[defect_type] ), [F1] )
```

Set the format of the shares to **Percentage** with 1 decimal, and of the F1 scores to 3 decimals (**Measure tools > Format**).

## 4. Check the numbers before you draw
Put these measures into **Card** visuals. Without any filter they must show:

<!-- numbers -->

| Measure | Value |
|---|---|
| Wafers | 24,036 |
| With a defect | 3,701 |
| Defect share | 15.4% |
| Average share | 15.1% |
| Lots above the limit | 154 |
| Need a check | 1,080 |
| Same as label | 98.2% |
| Die yield | 90.0% |
| Macro F1 | 0.912 |

<!-- end of numbers -->

If one is different, look first at the relationships (part 2) and at the number format (part 1).

## 5. Page "Overview"
1. Five cards in a row: `Wafers`, `Defect share`, `Need a check`, `Same as label`, `Macro F1`.
2. Pareto chart: choose **Line and clustered column chart**. X-axis: `dim_defect_type[defect_type]`. Columns: `With a defect`. Line: `Added up`. Filter on this visual: `is_defect` is 1. Sort by `With a defect`, largest first. Set the maximum of both axes yourself (the right one to 100%).
3. Bar chart: `dim_confidence_band[band]` and `Wafers`.
4. Text box: "Only wafers with a label. This is not the defect rate of a factory."
5. Colours: `#C9400B` for defects, `#17242B` for the line, `#1F6F9F` for confidence.

## 6. Page "Lots"
1. **Line chart**. X-axis: `dim_lot[lot]`. Y-axis: `Lot share`, `Average share`, `Upper limit`. For `Lot share`, switch the line off and the markers on. There are many lots, so the chart gets a scroll bar.
2. Filter on this page: `dim_lot[in_chart]` is 1.
3. Table: `lot`, `wafers`, `defects`, `Lot share`, `Upper limit`, `most_common_pattern`, `same_places_fail`, `change_after_place`. Filter on this visual: `above_limit` is 1. Sort by `Lot share`. For the number columns, choose **Don't summarize**.
4. `one_shared_problem` is 1 if the same die places fail on many wafers of the lot. `change_after_place` is the place in the lot where the defects start or stop. Both are hints, not proven causes.
5. Do not call it a trend. The lots are in order of their number. The dataset has no dates.

## 7. Page "Model quality"
1. **Matrix**. Rows: `dim_label[label]`. Columns: `dim_defect_type[defect_type]`. Values: `Wafers`. The rows are the labels, the columns are the answers of the model.
2. Table: `defect_type`, `Wafers with this label`, `F1`.
3. Text box: "Labels come from the public dataset. Some of them look wrong. The model shows a pattern, not a cause."

## 8. Filters
Add **Slicers** (filter boxes):
- `band` can be used on every page, but it does not change the numbers of the lots. `lot` can be used on every page.
- `defect_type` filters the answers of the model. Use it only on the Overview page. On the other pages it would change the shares and the scores, and they would be wrong.

Then save the file as `wafer_quality.pbix`. Power BI files can be large, so keep it out of Git.
