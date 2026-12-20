# SCRAP_ai

Your own language model — trained from scratch on **your** code and text,
running on a normal desktop CPU. No GPU required.

This repo contains **TinyGPT**: a small GPT-style transformer (~5 million
parameters by default), a data-prep pipeline, a training loop, a scraper
(`scrape.py`) that fills the corpus from the web or GitHub, and scripts to
keep your Ubuntu server in sync with this repo.

Default mission: teach it to program — **LuaU, Python, JavaScript, HTML, CSS**.

## What this can (and can't) do

Be honest with yourself about the hardware: an Intel i5 (9th gen), 8 GB RAM,
no GPU trains a *small* model, not ChatGPT.

| ✅ It can | ❌ It can't |
|---|---|
| Learn syntax, idioms and patterns from your code corpus | Reason about arbitrary code like Claude Code |
| Continue files "in the voice" of the projects you feed it | Build a whole app unattended with no help from you |
| Over weeks of training on more data, get noticeably better | Be a general-purpose assistant that chats about anything |
| Train unattended, resume automatically, save best checkpoints | Fine-tune Llama/Qwen or train billions of params (GPU needed) |

The model gets "smarter" from **more/better data** and **more training steps**
— both are free to run on your server, just let it go.

## Repo layout

```
setup.sh                 one-time server setup (venv + CPU PyTorch)
scrape.py                pull web pages / GitHub repos / local files into the corpus
install_auto_update.sh   cron job: git pull every 5 minutes
auto_update.sh           what the cron job runs
train.sh                 prep data + train (rebuilds tokens when data changes)
tinygpt/
  model.py               the transformer
  tokenizer.py           char / word tokenizers
  prepare_data.py        text + code files -> train.bin / val.bin
  train.py               training loop, checkpoints, live samples
  generate.py            talk to your trained model
data/starter/            code corpus shipped with the repo (day-one training)
data/sample/             tiny prose demo
data/corpus/             <-- YOUR scraped/own data goes here (never committed)
checkpoints/             trained models (never committed)
logs/                    auto-update log (never committed)
```

## Server quickstart

On the Ubuntu server (once the repo is pushed to GitHub):

```bash
git clone https://github.com/DevNoobed/SCRAP_ai.git
cd SCRAP_ai
git checkout arena/b0593a75-scrap-ai   # the branch this code lives on

./setup.sh                     # venv + CPU-only PyTorch + numpy
./install_auto_update.sh       # auto: git pull every 5 minutes

./train.sh                     # trains on the shipped starter code immediately
# grow the corpus whenever you like:
#   .venv/bin/python scrape.py --github owner/repo
#   .venv/bin/python scrape.py https://some.docs/page.html
```

Then just leave it running. Every 5 minutes the server pulls the latest code;
checkpoints and your corpus are gitignored so a pull never disturbs a training
run. Progress log:

```bash
tail -f logs/auto_update.log
```

If a run is interrupted (power cut, `Ctrl-C`, reboot), run `./train.sh` again —
it resumes from `checkpoints/tiny/latest.pt` where it left off.

### Windows users: doing this through PuTTY

PuTTY is only the remote terminal — the repo connection happens inside it.
One-time setup from a PuTTY session:

```bash
# 1. git (if missing)
sudo apt update && sudo apt install -y git

# 2. server SSH key for GitHub (repo is private)
ssh-keygen -t ed25519 -C "scrap-server"    # press Enter through prompts
cat ~/.ssh/id_ed25519.pub                   # copy the whole printed line
#    → github.com → Settings → SSH and GPG keys → New SSH key → paste → Add

# 3. clone
git clone -b arena/b0593a75-scrap-ai git@github.com:DevNoobed/SCRAP_ai.git
cd SCRAP_ai

# 4. setup + auto-update
./setup.sh
./install_auto_update.sh

# 5. data: starter code already ships with the repo — add more with scrape.py

# 6. train — nohup keeps it running after you close PuTTY
nohup ./train.sh > train.log 2>&1 &
tail -f train.log        # Ctrl-C stops watching only, not training
```

After this the server updates itself every 5 minutes; PuTTY back in only to
add data, watch `tail -f train.log`, or restart training with `./train.sh`.

## Training data — teaching it to code

The model reads raw text and learns to continue it. Feed it code, it learns
code. Feed it prose, it learns prose. You want code — so:

### Already included: `data/starter/`

The repo ships with ~2.2 MB of permissively-licensed source from 12 projects
(Luau: Iris, vide, ByteNet, lyra — Python: nanoGPT, Flask, Requests —
JavaScript: Express, FastClick, Chalk — plus HTML/CSS templates), so
`./train.sh` works on day one with zero setup. Sources and license texts:
`data/starter/SOURCES.md`.

### Growing it: `scrape.py`

```bash
# web pages (docs/tutorials) -> clean text, obeys robots.txt
.venv/bin/python scrape.py https://www.lua.org/manual/5.4/manual.html
.venv/bin/python scrape.py --file urls.txt          # one URL per line

# whole GitHub repos -> source files only (.py .js .lua .luau .html .css ...)
.venv/bin/python scrape.py --github TheAlgorithms/Python

# local files (HTML is cleaned to text automatically)
.venv/bin/python scrape.py saved_page.html snippet.py
```

Good targets: **Roblox Creator Docs, MDN, w3schools, docs.python.org,
javascript.info**, GitHub repos you admire (check the license first), tutorial
blogs. Whatever lands in `data/corpus/` is gitignored — it stays on your
server.

- Run `./train.sh` after adding files: tokens rebuild automatically.
- Size guide: 1 MB = demo, 10–100 MB = noticeably coherent, 500 MB+ = serious.
- **Consistency beats noise**: 10 MB of clean LuaU beats 10 MB of mixed junk.

## Making it smarter

In rough order of impact:

1. **More data** (see above) — biggest lever, period.
2. **More steps**: `./train.sh --steps 10000`
3. **Bigger model** (slower per step, smarter if data supports it):
   `./train.sh --n-embd 384 --n-layer 8 --block-size 256`
   Keep RAM in mind: model + optimizer state ≈ 16 bytes/param, so 8 GB box →
   stay under ~15M params total.
4. **Keep the char tokenizer for code** — identifiers like `getUserName` are
   near-unique, so a word vocabulary just wastes slots on `<unk>`. (Word mode
   exists for prose corpora: `--tokenizer word` in `prepare_data`.)
5. Watch the **val loss** in training output: it should fall steadily. If it
   rises, you're over-training — stop at the "new best" checkpoint.

## Talking to your model

```bash
.venv/bin/python -m tinygpt.generate --prompt "def train("
.venv/bin/python -m tinygpt.generate --prompt "local function " --tokens 400
```

`--temperature 0.7` = tamer, `1.2` = wilder. The prompt must overlap your
training data's vocabulary (char models: any text; word models: common words).

## Roadmap: your desktop app (phase 2)

Once training produces something usable, next up:

1. **`serve.py`** — a tiny HTTP API on the server wrapping `generate.py`, so
   anything on your network can ask the model for completions.
2. **A desktop app on your PC** — sends prompts to the server, drops the
   model's code into your editor or files.

Honest expectations: the model is a *pattern machine* — it proposes code in
the languages it learned, it doesn't reason or debug like Claude Code. The app
makes it convenient to use; **more data + more steps** make it smarter.

## Useful training flags

```bash
./train.sh --steps 5000 --max-minutes 120     # cap a run at 2h
./train.sh --batch-size 8                     # if RAM is tight
./train.sh --no-resume                        # start over
./train.sh --eval-interval 100                # more frequent checks
./train.sh data/mytext                        # train ONLY on one folder
```

Full list: `.venv/bin/python -m tinygpt.train --help`

## How auto-update works

`install_auto_update.sh` adds this cron entry:

```
*/5 * * * * /path/to/SCRAP_ai/auto_update.sh # SCRAP_ai auto-update
```

Every 5 minutes: `git pull --ff-only` → logged to `logs/auto_update.log`.
Running processes are unaffected (Python already loaded the old code);
`checkpoints/`, `data/`, and `logs/` are gitignored so pulls never conflict.
Remove it with `crontab -e` (delete the SCRAP_ai line).
