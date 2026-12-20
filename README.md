# SCRAP_ai

Your own language model — trained from scratch on **your** text, running on a
normal desktop CPU. No GPU required.

This repo contains **TinyGPT**: a small GPT-style transformer (~5 million
parameters by default), a data-prep pipeline, a training loop, and scripts to
keep your Ubuntu server in sync with this repo.

## What this can (and can't) do

Be honest with yourself about the hardware: an Intel i5 (9th gen), 8 GB RAM,
no GPU trains a *small* model, not ChatGPT.

| ✅ It can | ❌ It can't |
|---|---|
| Learn the style, vocabulary and facts of your corpus | Be a general-purpose assistant |
| Write more text "in the voice" of your training data | Answer questions about anything under the sun |
| Over weeks of training on more data, get noticeably better | Fine-tune Llama/Qwen (those need GPU + lots of RAM) |
| Train unattended, resume automatically, save best checkpoints | Train a billion-parameter model (ever, on this box) |

The model gets "smarter" from **more/better data** and **more training steps**
— both are free to run on your server, just let it go.

## Repo layout

```
setup.sh                 one-time server setup (venv + CPU PyTorch)
install_auto_update.sh   cron job: git pull every 5 minutes
auto_update.sh           what the cron job runs
train.sh                 prep data + train (rebuilds data when corpus changes)
tinygpt/
  model.py               the transformer
  tokenizer.py           char / word tokenizers
  prepare_data.py        .txt/.md/.jsonl  ->  train.bin / val.bin
  train.py               training loop, checkpoints, live samples
  generate.py            talk to your trained model
data/sample/             tiny demo corpus (replace with your own)
data/corpus/             <-- put YOUR training text here (never committed)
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

mkdir -p data/corpus           # drop .txt/.md/.jsonl files in here
./train.sh                     # tokenize + train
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

# 5. data: put .txt/.md files in data/corpus/ (WinSCP, or nano)

# 6. train — nohup keeps it running after you close PuTTY
nohup ./train.sh > train.log 2>&1 &
tail -f train.log        # Ctrl-C stops watching only, not training
```

After this the server updates itself every 5 minutes; PuTTY back in only to
add data, watch `tail -f train.log`, or restart training with `./train.sh`.

## Training data — what to feed it

The model reads raw text and learns to continue it. That's it. Good sources:

- `.txt` / `.md` files — books, notes, transcripts, chats you exported, docs
- `.jsonl` — one JSON object per line with a `"text"` field (scraped pages, etc.)
- Put everything in **`data/corpus/`** (subfolders are fine). The more the
  better: 1 MB is a demo, 10–100 MB is where it starts sounding coherent,
  500 MB+ is a real project.

Tips:

- **Consistency beats quantity**: if you want a pirate-bot, feed it 10 MB of
  pirate text, not 10 MB of mixed internet noise.
- The folder is gitignored — your data stays on the server only.
- First run `./train.sh` again after adding files: data rebuilds automatically.

## Making it smarter

In rough order of impact:

1. **More data** (see above) — biggest lever, period.
2. **More steps**: `./train.sh data/corpus --steps 10000`
3. **Bigger model** (slower per step, smarter if data supports it):
   `./train.sh data/corpus --n-embd 384 --n-layer 8 --block-size 256`
   Keep RAM in mind: model + optimizer state ≈ 16 bytes/param, so 8 GB box →
   stay under ~15M params total.
4. **Word tokenizer** once the corpus is several MB — words are bigger units,
   so the model "gets" meaning faster per step:
   ```bash
   .venv/bin/python -m tinygpt.prepare_data --input data/corpus --out data/tokens --tokenizer word
   rm -rf checkpoints/tiny        # vocab changed → can't resume old ckpt
   ./train.sh data/corpus
   ```
5. Watch the **val loss** in training output: it should fall steadily. If it
   rises, you're over-training — stop at the "new best" checkpoint.

## Talking to your model

```bash
.venv/bin/python -m tinygpt.generate --prompt "The captain said"
.venv/bin/python -m tinygpt.generate --tokens 400 --temperature 1.0
```

`--temperature 0.7` = tamer, `1.2` = wilder. The prompt must overlap your
training data's vocabulary (char models: any text; word models: common words).

## Useful training flags

```bash
./train.sh data/corpus --steps 5000 --max-minutes 120   # cap a run at 2h
./train.sh data/corpus --batch-size 8                   # if RAM is tight
./train.sh data/corpus --no-resume                      # start over
./train.sh data/corpus --eval-interval 100              # more frequent checks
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
