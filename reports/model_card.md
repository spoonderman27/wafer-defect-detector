# Model card

A model card says in one page what a model is for, how good it is, and when not to use it.

## What it is
- **Task:** look at one wafer map (outside, good die, failed die) and name one of 8 defect patterns, or "none".
- **Model:** ResNet18, a well-known neural network for pictures with 11 million numbers inside. It started from weights that had learned from normal photos (ImageNet) and was trained here for 20 epochs (20 times through all training wafers). The wafer map is resized to 64 x 64 cells, and no failed die is lost in the resize.
- **How it was chosen:** 17 experiments on validation data (`reports/experiments.csv`), then 3 runs with different start numbers. The best one was used, by a rule that was written before the test.
- **Files:** `models/best.onnx` (used by the dashboard, runs on a normal processor), `models/best.pt` (PyTorch), `models/final.json` (settings).
- **Made by:** a personal learning project, built with Claude Code in December 2026. It is not a product of any company.

## What it is for
- Learning, and showing how such a tool could work in quality engineering.
- Sorting wafer maps before an engineer looks at them, as a demonstration on public data.

## What it is not for
- Decisions in a real factory. It was never tested on wafers from another source.
- Finding the cause of a problem. The pattern is only a hint.
- Wafers with a new kind of pattern, or with two patterns.
- Judging a lot alone. The lot pages give hints for a person.

## Data
- WM-811K, a public set of 811,457 wafer maps (Wu, Jang and Chen, 2015). 172,950 have a label, 169,680 stay after cleaning.
- Split by groups of lots: 121,591 for training, 24,053 for validation, 24,036 for the test. Lots with the same or almost the same wafer map are in the same group.
- The test set was opened once, after all choices about the model were made. The dates and reasons are in `reports/test_openings.md`.

## Results on the test set

<!-- numbers -->

| Model | Macro F1 (test) | 95% range | Accuracy (test) |
|---|---|---|---|
| Always "none" | 0.102 | | 84.5% |
| Baseline: LightGBM, class weights | 0.875 | 0.855 to 0.889 | 97.0% |
| **Final: ResNet18, 64 px** | **0.912** | 0.895 to 0.925 | 98.2% |

| Pattern | Test wafers | F1 baseline | F1 final |
|---|---|---|---|
| none | 20,310 | 0.986 | 0.992 |
| Center | 635 | 0.932 | 0.951 |
| Donut | 83 | 0.854 | 0.911 |
| Edge-Loc | 745 | 0.813 | 0.879 |
| Edge-Ring | 1,448 | 0.979 | 0.989 |
| Loc | 505 | 0.747 | 0.828 |
| Near-full | 21 | 0.952 | 0.952 |
| Random | 120 | 0.866 | 0.914 |
| Scratch | 169 | 0.743 | 0.790 |

<!-- end of numbers -->

The baseline is LightGBM: a classic method that asks many small yes/no questions about 35 numbers of each wafer. "Class weights" means that rare patterns count more when it learns.

The 95% range comes from drawing the groups of lots again 2,000 times (bootstrap). It shows the luck of the test wafers. It does not show the luck of training: three runs with other start numbers differed by 0.005 on validation.

**Is the gain over the baseline real?** The gain is 0.037, with a 95% range of 0.020 to 0.058, so the total gain is clear. For Donut, Near-full and Scratch alone, the gain could still be luck, because these patterns are rare.

## Can we trust it?

These checks were made after the test. They did not change the model.

| Change of the 24,053 validation wafers | Macro F1 |
|---|---|
| Nothing changed | 0.918 |
| All failed dies removed | 0.102. It always says "none". That is right: it does not invent a defect. |
| Failed dies moved to random places | 0.277. The wafer size and the number of failed dies are the same, so the model needs the pattern. |
| Wafer turned by 90 degrees | 0.919 |
| 2% of the dies changed at random | 0.891 |
| 5% of the dies changed at random | 0.850 |

| Other view on the test wafers | Wafers | Final model | Baseline |
|---|---|---|---|
| All (the main result) | 24,036 | 0.912 | 0.875 |
| Only one wafer of each group of almost identical maps | 23,767 | 0.907 | 0.871 |
| Without wafer sizes that have nearly always the same defect in training | 22,929 | 0.908 | 0.867 |

- **Wafer size is a hint in this dataset.** Some sizes have only one kind of defect. For example, all training wafers with 53 x 52 dies are Edge-Ring. The tests above show that the size alone is not enough for the model, but it may help a little.
- **Confidence:** the average difference between confidence and real result is 0.4 percentage points (4.1 before the correction with temperature scaling: one number, found on validation wafers, that makes the confidence more honest). But this is mostly because of the many easy wafers. When the model names a defect, it is 96% confident on average and right in 93%. Between 60% and 90% confidence it is right in about 6 of 10 wafers. So it is too sure there.
<!-- check -->
- **Human check:** "none" needs at least 98.8% confidence, a named defect 88%. If it is lower, a person checks the wafer. This is 4.5% of the test wafers (1,080). A person then sees 69% of all mistakes, and 134 mistakes are not seen. For the other wafers, 99.4% have the same answer as the label. This number is high because most wafers have no pattern. With a defect label it is 97.3%, for Loc 90.6% and for Scratch 89.8%.
- **Missed defects:** 167 of 3,726 defect wafers are called "none". A person checks 131 of them. Nobody checks the other 36.
- **Why two limits?** A missed defect counts as much as 10 other mistakes, and at most 5% of the validation wafers may go to a person. Both limits follow from these two choices. They were calculated on validation wafers, but after the test (see `reports/test_openings.md`). The first version had one limit of 97%: then a person checked 4.4%, and nobody checked 60 of the missed defects. The price: now 134 mistakes of all kinds are not seen, before it was 98. For the unchecked wafers, 99.42% have the same answer as the label, before 99.57%.
- **Wafers without a label** need a check more often: 17.7%. The reason is not known. So do not promise about 5% work on new data.
- **Two patterns on one wafer:** the failed dies of two validation wafers were put on one wafer, 1,000 times. In 55% the model was sure about one of the two names. In 15% it was sure about a name that is not on the wafer. Nobody would check these wafers.
- **How good can any model be?** 3,189 maps are in the training and validation lots twice, each time with its own label. In 106 pairs at least one label is a defect. In 14 of these the two labels are different. So a score of 1 is not possible.
- **Heatmap:** all dies in the hottest 10% of 300 validation wafers were made good. The confidence fell from 97% to 53%. With 10% at random places it fell only to 89%. So the marked place matters. But it is a rough hint with 8 x 8 cells: for a ring it often marks only one part, and for "none" and Near-full it says little.
- **Speed:** 132 to 193 wafers per second on a normal laptop processor (4 threads). A warm laptop is slower. One wafer needs about 6 milliseconds.
<!-- end of check -->

## Mistakes

`figures/worst_mistakes.png` shows the 24 wrong answers where the model was most sure. This is the opinion of the AI tool that built this project (Claude Code). It is not from a wafer expert, and the owner has not checked it yet.

- In about 5 of 24 the model is clearly wrong. Example: a straight vertical line that it calls "none".
- In about 4 of 24 the answer of the model looks better than the label. Example: a clear group in the middle with the label "none".
- In the other 15 the pattern is so faint that both answers are possible.

The largest group of mistakes is a faint Edge-Loc, Loc or Scratch wafer that the model calls "none" (140 of 428).

## Limits

- It knows only 8 patterns and gives one answer for each wafer. A new pattern gets a wrong name.
- The dataset is old (published in 2015) and comes from one source. Other products, tools or factories need a new test first.
- Near-full has only 21 test wafers and Donut only 83. These scores can change much by luck.
- The model learned only from wafers with a label. In the dataset, about 4 of 5 wafers have no label, and nobody knows if they are different. An experiment after the test also learned from wafers without a label. On validation wafers it was a little better on average (0.921, before 0.916), but not in every run. So it is not used (see `what_we_learned.md`).
- Before real use: test with own wafers, let two experts label the same wafers, run it next to people first, and watch the results over time.

## How to use it with care

These are proposals of this project. Nobody has tried them in a factory.

- **Check some sure answers too.** Every week, a person looks at some random wafers with a sure "no pattern". If there is no mistake in 600 wafers, less than 0.5% of the sure "no pattern" answers are wrong (with 95% confidence). In the dashboard, the page Check has a sample of 50 sure answers of all kinds.
- **Watch the share of unsure wafers.** On the test it is 4.5%. If it goes up, the wafers have changed or something is wrong with the data. Then stop and look.
- **Know the version.** Every answer in the database belongs to one model version and to the fingerprint (SHA-256, a number that changes if one byte changes) of the model file.
- **Who decides?** The model never holds or scraps a lot. A person does.
