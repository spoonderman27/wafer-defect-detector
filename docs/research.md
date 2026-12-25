# Research notes

All pages were opened on 24 December 2026, unless a line says something else. The notes are short summaries, not quotes.
Pages that did not open are listed at the end, and nothing from them is used as a fact.

## 1. How wafer maps are used

A **wafer** is a thin round disc of silicon. Many chips are made on it at the same time. One chip on the wafer is called a **die**.
At the end of production every die is tested. A **wafer map** is the round picture of these results: which die passed, which die failed, and where.

The position of the failed dies is a clue. Failures spread evenly are often normal background. Failures that make a shape (a ring, a line, a spot) often come from one cause that somebody can find and fix [S1].
Intel describes the same use in public: software looks for failure patterns on finished wafers, finds known and unknown ones, and tells the engineers early [U1].

### What the 9 classes look like, and what they are often linked to

A shape is a starting point for a question. It is not proof of a cause. The sources do not fully agree with each other, so both are shown.

| Class | What you see | Often linked to (starting point only) | Source |
|---|---|---|---|
| none | No clear shape, only a few scattered failures | Normal background | [S2] |
| Center | A cluster in the middle | Spin or dispense problems, or the middle of a process chamber. Also uneven polishing (CMP), or chemical stains | [S2] [S3] [S1] |
| Donut | A ring between the middle and the edge | Photoresist that lands back on the wafer, spin problems, or a tool problem | [S2] [S1] |
| Edge-Loc | A cluster at one part of the edge | Handling contact, a local edge fault, or uneven polishing | [S2] [S1] |
| Edge-Ring | A band around the whole edge | Edge effects in deposition or etching. One paper names layer misalignment | [S2] [S3] |
| Loc | A cluster that is not in the middle and not at the edge | I found no opened source with a clear cause. A local fault is a reasonable guess, but it is only a guess | none |
| Near-full | Almost every die fails | A gross fault, for example a wrong recipe or a skipped step | [S2] |
| Random | Many failures everywhere, no shape | Particles or general contamination | [S2] |
| Scratch | A thin line or arc | Handling, or the polishing tool (CMP) when it is an arc | [S2] [S3] |

Words: **CMP** is chemical mechanical polishing, a step that makes the wafer flat. **Photoresist** is the light-sensitive layer used to print the pattern. **Deposition** adds a thin layer, **etching** removes parts of it.

Note: [S2] is a blog of a company that sells inspection software. It gives no study for its cause list. [S1] and [S3] mention causes only in their introductions. So the evidence for causes is weak, and the guide says so.

## 2. Published work on WM-811K

**WM-811K** is a public set of 811,457 real wafer maps. It was published by Wu, Jang and Chen in 2015 [P1]. Only about 172,950 maps have a label from an expert.

### What good work does
- **Keeps lots together.** A **lot** is a group of wafers (usually up to 25) made together. They look alike. If one lot is in training and in test, the test is too easy. The paper [P3] uses a 70/15/15 split by lot for this reason.
- **Looks for identical maps.** The audit in [P2] found 92 exact maps that are in both the official training part and the official test part. It joins lots that share an identical map into one group ("strict groups"). This project uses the same rule.
- **Uses macro F1.** Most labelled wafers have the label "none". A model that always says "none" gets a high accuracy and is useless. Macro F1 gives every class the same weight.
- **Reports uncertainty.** [P2] uses a bootstrap over groups. This project does the same.

### What often goes wrong
- **Balancing or copying before the split.** [P4] makes new artificial maps "for all samples" of a class and reports 98.6% accuracy. The paper says that it split first, but it gives different information about its split in different places. It is not clear that the test set is free of artificial or related maps.
- **Balanced test sets.** Some papers first make all classes the same size (for example about 2,000 each in [P5]). The scores then cannot be compared with the real mix of wafers.
- **The split is not described.** [P5] does not say how training and test were separated.
- **Labels are not perfect.** [P6] says WM-811K has clear label noise. [P2] found 3 pairs of identical maps with different labels.
- **A shortcut may exist.** In [P2], a model that sees only the wafer layout and no failures still gets macro F1 0.38 on 8 classes, when guessing gives 0.125. So the wafer size and shape alone carry information about the class. The model card of this project has a check for this.

### Fair numbers to compare with
| Work | Split | Classes | Macro F1 |
|---|---|---|---|
| [P3] ResNet18 + CBAM | by lot, 70/15/15 | 9, with none | 0.849 |
| [P3] DenseNet121 | by lot, 70/15/15 | 9, with none | 0.853 |
| [P2] small CNN | strict groups, 3 folds | 8, without none | 0.856 |

These are not the same test wafers as in this project, so they only show the normal range. A score of about 0.85 to 0.90 is realistic with an honest split. A score of 0.98 or more on this data should make you ask how the split was done.

## 3. Public examples of AI in quality work

"Self-reported" means that the company says it about itself and nobody independent checked it.

| Id | Area | What it is about | Result claimed | Type |
|---|---|---|---|---|
| [U1] | Wafer maps, yield | Intel IT finds failure patterns on end-of-line wafers, for all wafers | More than 90% accuracy on known patterns | Self-reported |
| [U2] | Predictive maintenance | Siemens: sensor data warns before a fab tool stops | Up to 30% less downtime is given as an example target, not as a measured result | Vendor |
| [U3] | Predictive maintenance | Seeq: finds unusual behaviour of support equipment (for example chillers) at a semiconductor company without a name | 30 to 40% less downtime | Vendor |
| [U4] | Fault detection | Bosch wafer fab in Dresden: AI finds unusual process behaviour early | Words only, no number | Self-reported (2023), only one sentence under a picture |
| [U5] | Visual inspection, test data | Bosch: AI checks solder joints, so people look at only a small part of the pictures. Other plants use test data and sound | Mostly words | Self-reported (2023) |
| [U6] | Defect prevention | Rockwell Automation, Singapore: agents point to quality risks and suggest fixes | 35% fewer defects per unit | Self-reported, Microsoft story |
| [U7] | Complaints and 8D | Car industry study: AI sorts complaints and helps to fill in the 8D report | 100% fewer repeats, but in one single case. The abstract gives no time period for this number | Research, one small case |
| [U8] | 8D reports | Siemens: the quality system fills in the 8D report from data that is already there | None. This page is not about AI | Vendor |
| [U9] | Document search, FMEA | A chatbot that answers questions from FMEA data | Tested with users, no number in the abstract | Research |
| [U10] | Root cause, FMEA | Reuses FMEA sheets from several lines to suggest causes (car pressure sensors) | Ranking score 0.719 against 0.450 for simple document search | Research |
| [U11] | Failure analysis | An assistant that plans steps and searches data for semiconductor failure analysis. Writing reports is named as something it could do | No number in the abstract | Research |
| [U12] | Failure analysis reports | Writes a draft report from a defect picture and tool data. Part of the pictures come from WM-811K | 92.1% accuracy on 140 validation pictures, and 2.1 points less in another run | Research |
| [U13] | Virtual metrology | Estimates the etch depth from sensor data, so fewer wafers need a real measurement | Fewer measurements at close accuracy | Research |
| [U14] | Virtual metrology | Keeps such a model correct when the process slowly changes | Better than the methods it was compared with, no number in the abstract | Research |
| [U15] | Supplier quality | Copilot in Excel and Power BI brings inspection reports and supplier ratings together | None, demonstration only | Guide |
| [U16] | Inspection checks | A Copilot Studio agent checks the process against the work rules, and operator entries against inspection reports | None, demonstration only | Guide |
| [U17] | Customer complaints, recall | Copilot helps to find affected customers and to draft messages | None, demonstration only | Guide |
| [U18] | Factory questions | An agent answers questions from production and quality systems | None, demonstration only | Guide |

What this list shows:
- The clear results are where many similar pictures or signals exist and a person checks the unclear ones.
- Most published numbers come from the seller or from the company itself. A good register writes this next to the number.
- Text work (8D, FMEA, reports) is a popular topic now, but most of the evidence is still small studies.

**8D** is a problem-solving report with eight steps. **FMEA** is a table of what could fail, how bad it would be, and what prevents it. **Virtual metrology** means estimating a measurement from tool data and not measuring every wafer.

## 4. What a late find costs

- **Rule of ten** (also "1-10-100 rule"): a rule of thumb in chip testing. A bad part costs about ten times more at each later step, for example after packaging and not on the wafer [C1]. The article says that the numbers are only approximate. It is not a measurement.
- What this means for our tool: a missed defect is worse than a false alarm. So "no pattern" needs more confidence than a named defect before nobody checks it.

## 5. How quality dashboards look

- **Yield** is the share of good dies. It is normally the first number on the page.
- **Pareto chart**: bars from the largest to the smallest, with a line that adds up to 100%. It shows which few problems cause most of the trouble. Microsoft calls it one of the seven basic quality tools [D1].
- **p-chart**: one point per lot, showing the share of defective units. The middle line is the average share p. The limits are p plus and minus 3 × √(p(1−p)/n), where n is the number of units in the lot [D2]. Small lots get wider limits. The formula assumes that the units are independent. Wafers in one lot are not fully independent, so many points can be outside the limits. The dashboard says this.
- **Wafer map gallery**: many small maps next to each other, so the eye can compare shapes. Intel's page describes reports of patterns with their effect on yield [U1].

What this means for our dashboard: few numbers, every number can be opened to see the wafers behind it, one colour for one meaning, and the unclear cases are shown first.

## Sources

**Wafer maps and causes**
- [S1] Ezzat, Liu, Hochbaum, Ding (2020), spatial filtering of wafer maps. https://ar5iv.labs.arxiv.org/html/2006.13824
- [S2] Averroes (company blog), how to read wafer defect maps. https://averroes.ai/blog/wafer-defect-map-analysis
- [S3] Jo and Lee (2021), one-class classification for wafer maps. https://ar5iv.labs.arxiv.org/html/2107.08823

**Cost of late finds**
- [C1] M. Moitzi, NXP Semiconductors (2026), "The Economics of Where You Catch It: Test, Yield, and the Cost of Late Detection" (company blog). https://www.nxp.com/company/about-nxp/smarter-world-blog/BL-ECONOMICS-TEST-YIELD-COST-LATE-DETECTION

**WM-811K**
- [P1] Wu, Jang, Chen (2015), "Wafer Map Failure Pattern Recognition and Similarity Ranking for Large-Scale Data Sets", IEEE Transactions on Semiconductor Manufacturing 28(1), 1 to 12. I saw the library record and abstract in search results, not the full paper. Dataset page: https://www.kaggle.com/datasets/qingyi/wm811k-wafer-map
- [P2] Tolani (2026), "Hidden Clues in WM-811K". https://arxiv.org/html/2611.31292
- [P3] Jia, Zhao, Li (2026), explanation auditing for visual inspection. https://arxiv.org/html/2605.14255
- [P4] Bao, Li, Yang, Jia (2024), autoencoder-based augmentation. https://arxiv.org/html/2411.11029v1
- [P5] Wei, Zhao, Zheng, Zeng (2023), semi-supervised classification. https://arxiv.org/html/2311.12840
- [P6] Xu, Lian (2026), WaferSAGE. https://arxiv.org/html/2604.27629

**Use cases**
- [U1] https://www.intel.com/content/www/us/en/it-management/intel-it-best-practices/transforming-manufacturing-yield-analysis.html
- [U2] https://blogs.sw.siemens.com/electronics-semiconductors/2026/08/13/ai-driven-predictive-maintenance-solving-semiconductor-fab-uptime-challenges/
- [U3] https://www.seeq.com/resources/blog/intel-seeq-ai-cut-downtime-in-semiconductor-manufacturing/
- [U4] https://bosch-presse.de/pressportal/de/en/artificial-intelligence-at-the-dresden-plant-260803.html
- [U5] https://bosch-presse.de/pressportal/de/en/how-bosch-uses-ai-in-manufacturing-260800.html
- [U6] https://microsoft.com/en/customers/story/27644-rockwell-automation-azure
- [U7] https://www.mdpi.com/2076-3417/15/20/11262
- [U8] https://www.siemens.com/en-us/technology/8d-report/
- [U9] https://arxiv.org/abs/2406.18114
- [U10] https://arxiv.org/abs/2510.15428
- [U11] https://arxiv.org/abs/2506.15567
- [U12] https://arxiv.org/html/2604.13236v1
- [U13] https://arxiv.org/abs/2612.06659
- [U14] https://arxiv.org/abs/2611.00806
- [U15] https://adoption.microsoft.com/en-us/scenario-library/manufacturing/supplier-quality-optimization/
- [U16] https://adoption.microsoft.com/en-us/scenario-library/manufacturing/manufacturing-inspector-agent/
- [U17] https://adoption.microsoft.com/en-us/scenario-library/manufacturing/recall-management
- [U18] https://adoption.microsoft.com/en-us/scenario-library/manufacturing/improve-factory-operations/

**Dashboards**
- [D1] https://support.microsoft.com/en-US/Excel/create-a-pareto-chart
- [D2] NIST handbook, proportions control charts. https://itl.nist.gov/div898/handbook/pmc/section3/pmc332.htm

**Did not open** (nothing from these pages is used as a fact): pages on semi.org, micron.com, mckinsey.com and asq.org refused or timed out. mirlab.org, the original home of the dataset, also timed out.
