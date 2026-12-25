# Wafer defect detector

[![Drawing a scratch on a wafer map, and the model names it](docs/intro.gif)](https://youtu.be/XjX5qZ45lG8)

**[Open the app](https://spoonderman27.github.io/wafer-defect-detector/)** (nothing to install, computer or phone)  |  **[Watch the video](https://youtu.be/XjX5qZ45lG8)** (YouTube, 90 seconds, quiet music)

A side project to understand wafer maps, one real topic from chip making. I picked it because you can see the problem with your own eyes.

It uses public data only and is not a product of any company.

## What is a wafer map?

Many chips are made together on a round disc, the **wafer**. At the end, every chip gets a test. Mark the failed ones, and you have a **wafer map**.

The failed chips often form a shape: a ring, a scratch, a spot in the middle. The shape is a clue about what went wrong. A scratch, for example, can come from handling. The app names the shape. It does not know the cause.

![Examples of the patterns](reports/figures/class_examples.png)

## What you can do in the app

| Page | What it is for |
|---|---|
| **Try it** | Draw your own defect and watch the answer change. Or guess a real wafer before the model does. Start here |
| **Overview** | Which defect is the most common, and what to look at first |
| **Lots** | A lot is a group of up to 25 wafers made together. See if they share a problem, and where in the group it starts |
| **Wafers** | All 24,036 test wafers with filters. Open one to see where the model looked |
| **Check** | You decide first, then you see what the model and the expert said |
| **Model** | How good it is, and where it fails |
| **AI ideas** | 14 ideas for AI in quality work, each with a public source |

The technical words are explained under **Words** at the top right.

## Put it on your phone

1. Open [the app](https://spoonderman27.github.io/wafer-defect-detector/) in Safari (iPhone) or Chrome (Android).
2. iPhone: tap **Share**, then **Add to Home Screen**. Android: open the menu, then **Add to Home screen**.
3. Open it once from the home screen with internet and wait until it is saved (about 28 MB).

After that it opens from its icon like any other app, **also without internet**.

The model runs on your own device. Your drawings and your answers stay there.

## How good is it?

Tested on 24,036 wafers that the model had never seen:

| | Average score of the 9 patterns (macro F1, 1 is perfect) | Same answer as the expert |
|---|---|---|
| Always saying "no pattern" | 0.102 | 84.5% |
| Simple model (LightGBM) | 0.875 | 97.0% |
| **This model (ResNet18)** | **0.912** | **98.2%** |

What it cannot do well:

- It misses 167 of 3,726 defect wafers. When it is not sure, it asks a person. That catches 131 of them, so 36 slip through.
- Scratch (0.790) and Loc (0.828) are the hardest patterns.
- If a wafer has two patterns, it names only one, and sometimes a wrong one.
- It was tested on one public dataset. On wafers from another factory it can be much worse.

More numbers: [model card](reports/model_card.md). What the experiments showed: [what we learned](reports/what_we_learned.md).

## What is in this repo

| Folder | What is inside |
|---|---|
| `docs/` | The web app that you can open above, the video, and notes with sources |
| `app/`, `phone/` | The code of the app |
| `wafer/`, `scripts/` | Data cleaning, training, testing |
| `sql/`, `exports/` | 10 SQL questions, files for Power BI and Excel |
| `reports/` | Results, experiments, pictures |
| `tests/` | Automatic tests |

Made with Python, PyTorch, ONNX, FastAPI, SQLite and plain JavaScript.

<details>
<summary>Run it on your own computer (Windows)</summary>

The trained model and the database are too large for this repo, so you have to build them. Training needs an NVIDIA graphics card. To just use the app, open the link at the top.

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Then run the scripts in `scripts/` in the order of their numbers, 01 to 10. The start of each file says what it does. After that, `Open dashboard.cmd` starts the app.

</details>

## About the AI help

This project is AI-assisted. I used Claude Code, an AI tool for programming, for most of the code, the training and the texts. I set the goal and the rules, asked for the changes, and tested the app.

## Music

The video uses piano sounds: [Salamander Grand Piano](https://github.com/sfzinstruments/SalamanderGrandPiano) by Alexander Holm ([CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)). The single keys were cut, tuned and put together to a new tune.

## Data

M.-J. Wu, J.-S. R. Jang and J.-L. Chen (2015), "Wafer Map Failure Pattern Recognition and Similarity Ranking for Large-Scale Data Sets", *IEEE Transactions on Semiconductor Manufacturing*, 28(1), 1 to 12. The dataset WM-811K is on [Kaggle](https://www.kaggle.com/datasets/qingyi/wm811k-wafer-map), marked "CC0: Public Domain".
