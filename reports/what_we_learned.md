# What the experiments taught us

All scores here are validation macro F1. The test set was not used.

**Words in this file**
- **E01 to E17**: the numbers of the experiments. The details are in `experiments.csv`.
- **Network, CNN**: a model that learns shapes from pictures. **ResNet** is a well-known kind of CNN that can have many layers.
- **Epoch**: one time through all training wafers. **Learning rate**: how large the steps are when the network learns.
- **Training loss**: how wrong the network is on its own training wafers. Very low can mean that it learned them by heart.
- **Overfitting**: good on the training wafers, worse on new ones.
- **Focal loss**: a way of training that looks more at the hard wafers. **Label smoothing**: a way of training that does not trust any label by 100%.
- **Mixed precision**: calculating with shorter numbers, to be faster on the graphics card (GPU).
- **Seed**: the start number for everything random. **Finer last stage**: the last part of the network keeps a picture of 8 x 8 cells, not 4 x 4.

1. **E01, E02: a resize that keeps every failed die.** A normal resize skips some dies on wafers that are wider than 64 dies, and a thin line could disappear. But only 2% of the wafers are that large. The score went from 0.840 to 0.848, which is the size of luck, and Scratch did not get better (0.693 to 0.671). So a gain was not shown. The careful resize is kept because it is logical and costs nothing.
2. **E02 to E03: the kind of network matters most so far.** A plain small CNN (0.848) is worse than the simple baseline (0.873). A small ResNet is better than both (0.888). F1 for Scratch goes from 0.671 to 0.777, and for Loc from 0.693 to 0.785.
3. **Mistakes of E03** (picture: `figures/validation_mistakes_E03.png`). Most mistakes are weak Loc, Edge-Loc and Scratch patterns that the model calls "none", often with 100% confidence. The training loss is very low (0.007), so the network remembers its training wafers. This is overfitting. Next step: turn and mirror the wafers, so it sees more variety.
4. **E04: turning and mirroring helps** (0.888 to 0.902). A wafer that is turned by 90 degrees or mirrored has the same pattern, so the label stays true. Scratch goes from 0.777 to 0.825 and Loc from 0.785 to 0.822. The training loss is 0.052, so there is much less overfitting. The wafer is never moved or zoomed, because an edge defect must stay at the edge.
5. **E05, E06: giving rare classes more weight does not help.** The model finds more Scratch wafers (E06: 157 of 169, before 139), but it also calls 59 normal wafers "Scratch" (before 14). E05 is almost the same. Macro F1 is lower or the same. In a real factory this could still be the right choice, if a missed defect costs more than a false alarm.
6. **Mistakes of E04** (picture: `figures/validation_mistakes_E04.png`). Some are clear errors of the model, for example short lines that it calls "none". In many others the label is a matter of opinion: "none" wafers with a clear ring at the edge, or a "none" wafer with a small group in the middle that the model calls Center. This is a limit for every model on this data. Next step: more variety (any angle), and two ways to handle hard or doubtful labels (focal loss, label smoothing).
7. **E07: turning by any angle is worse** (0.890). Quarter turns only move the dies. A turn by 17 degrees needs a new resize, and this breaks thin lines: Scratch falls from 0.825 to 0.759. So "more variety" is not always better.
8. **E08: focal loss gives no gain** (0.898). It looks more at hard wafers. Here many hard wafers have a doubtful label.
9. **E09: label smoothing 0.05** (0.906) is the best so far. It tells the network not to trust any label by 100%. The gain over E04 is only 0.005. One training run can differ by about this much by luck, so this is a weak result, but the setting is simple and fits the doubtful labels.
10. **Averaging the answers over 8 turned pictures** was checked with E04 (0.902 to 0.905) and E09 (0.906 to 0.904). No clear gain, and it is 8 times slower. Not used.
11. **E10, E11, E12: three technical checks.** An average of the weights over time gives no gain (0.903). A flat learning rate is much worse (0.875), so the falling plan stays. Training without mixed precision gives the same quality (0.902) but takes 19.5 minutes, not 14.6, and the GPU reached 87 C once.
12. **How much is luck?** E09, E10 and E12 are almost the same recipe. They have 0.906, 0.903 and 0.902. So differences under about 0.005 say nothing.
13. **E13: a ResNet18 that already learned from normal photos** (0.914) is the best single run. It is about 0.01 above the three runs in point 12. Scratch goes to 0.830 and Donut to 0.867. It finds more faint scratches: 20 were called "none", not 29 to 36 as in the three small networks.
14. **E14: larger pictures (96 px) do not help** (0.903) and need 44 minutes. Only 2% of the wafers are wider than 64 dies, so there is little to gain.
15. **Mistakes of E13** (picture: `figures/validation_mistakes_E13.png`). The same kinds as before: faint Loc, Edge-Loc and Scratch wafers called "none". For several of them I also cannot see the pattern of the label. Next step: is the gain from the photo training or from the larger network (E15), and does longer training help (E16)?
16. **E15: the same network from zero** gets 0.911, almost the same as with the photo training (0.914). So the photo training is not the main reason for the gain. The larger network is the most likely reason, but E13 and E15 also use a lower learning rate (0.0005, not 0.002), so this is not fully proven. The photo training only makes the first epochs faster.
17. **E16: longer training (20 epochs, not 12)** is the best run (0.922). Scratch goes from 0.830 to 0.853 and Donut from 0.867 to 0.893. The score still jumps by about 0.01 between two epochs in the middle, and becomes steady only at the end, when the learning rate is low.
18. **E17: a finer last stage** (8 x 8 cells, not 4 x 4) has the same quality as E13 (0.916 against 0.914), but a much better heatmap. On validation wafers, the marked area has more failed dies: for Edge-Ring 32% (before 19%), for Loc 32% (before 21%), for Center 41% (before 26%). A person can check the answer more easily, so it is kept.

## The final recipe

ResNet18 with photo training, 64 px, 20 epochs, quarter turns and mirror, label smoothing 0.05, finer last stage. This is E16 plus E17. The two changes together were not tested before the three final runs.

Is the simpler small network (E09, 0.906) good enough? The larger one is about 0.01 to 0.02 better (all four runs E13, E15, E16 and E17 are higher than all three runs E09, E10 and E12). This is probably more than luck, so the larger one is used. The comparison is not perfect: the larger network also had a lower learning rate, and the small one was never trained for 20 epochs. The price is a model file of about 45 MB and a slower answer on a normal processor.

## Three seeds of the final recipe

| Seed | Validation macro F1 |
|---|---|
| 0 | 0.9170 |
| 1 | 0.9125 |
| 2 | 0.9178 |
| Average of the three networks | 0.9181 |

- The three seeds differ by 0.005. This is the size of luck between two runs of the same recipe.
- E16 had 0.922, higher than all three seeds. So E16 was partly lucky. This is normal when the best of 17 runs is chosen. It is one reason why the test set must be separate.
- The average is not at least 0.003 better than the best seed. The rule from before says: use the best single network, seed 2.
- All 17 experiments and the 3 seeds together took 359 minutes of training.

## After the test: can the model learn from wafers without a label? (S01)

The dataset has 638,507 wafers without a label. In this experiment, the three networks of the final recipe first named these wafers. A new network then learned from the expert labels and from these computer answers together. This way of training is called a **noisy student**. Lots that share a wafer with validation or test, or hold nearly the same map, were left out. The test was not used.

| Seed | Final recipe | With wafers without a label | Difference |
|---|---|---|---|
| 0 | 0.9170 | 0.9225 | +0.0055 |
| 1 | 0.9125 | 0.9244 | +0.0119 |
| 2 | 0.9178 | 0.9171 | -0.0007 |
| Average | 0.9158 | 0.9213 | +0.0056 |

- The rule was written down before the runs with seed 1 and 2: the average must be at least 0.005 better, **and** every seed must be better. The first part is just reached, the second is not. So this is **not a clear win**, and the final model stays.
- It probably helps a little. To be sure, more seeds are needed. Each one takes about one hour.
- The code is in `scripts/14_unlabelled.py`, the numbers are in `unlabelled_experiment.csv`.
