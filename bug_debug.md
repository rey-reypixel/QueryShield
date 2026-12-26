# Bugs & debugging log

What broke, how we found it, what we did, and what we learned.

Status key: ✅ fixed · ⚠️ worked around · 🔓 still open

The decisions behind the build are in [`what_we_did_&_why.md`](what_we_did_&_why.md).

---

## The ones that changed our results

#### A. Broken gauges were too easy to spot ✅
- **What:** the false alarm figures looked good, but on screen they fell apart. We ran 40
  random failing gauges through the finished system and **35 crossed 70**, even with the
  satellite.
- **Why:** a simulator mistake. In training, floods could begin at any point in the
  12-hour window, but faults never began in the last 2 hours. So the model learned a
  shortcut: "if the rise only just started, it must be real".
- **Fix:** faults and floods now begin over the same span. We retrained everything.
- **Result:** with the retrained models, 88 of 100 random failing gauges stayed below 70.
- **Side effect:** India had already been scored before we found this, so it was scored
  more than once. The design choices came from Spain and Nigeria, and the README says so.
- **Lesson:** a simulator can leak the answer. A good score on simulated data means
  little until you watch the whole system run.

#### B. The network saving was too good ✅
- **What:** one connection looked about 72% faster than reconnecting.
- **Why:** our fake network slept once per packet, one after another. Real packets travel
  together. Reconnecting sends more packets, so it was punished unfairly.
- **Fix:** each packet now gets its own delivery time, so packets sent together arrive
  together.
- **Result:** about 65%, at 20, 50 and 100 ms.
- **Lesson:** when a result flatters you, check the measuring tool first.

#### C. The satellite added nothing ✅
- **What:** the first fusion model was no better than the river gauge alone.
- **How we found the cause:** we gave the model a *perfect* satellite reading. For images
  under 3 hours old, its AUC reached 0.915, against 0.857 for our model and 0.806 for the
  gauge alone. So the idea worked and our training didn't.
- **Why:** three problems at once.
  1. Both models were undertrained.
  2. The CNN passed on 32 numbers per image, and fusion memorised the training tiles.
  3. Fusion had to relearn the river from scratch.
- **Fix:** train fully with three seeds, pass on only the flooded share, and start fusion
  from the trained river model.
- **Lesson:** test with a perfect input first. It tells you whether to fix the idea or
  the training.

#### D. Two parts of the CNN disagreed about the same image ✅
- **What:** on our flooded demo tile, the flood map marked 36% as water while the CNN's
  separate "flooded share" output said 6.5%.
- **Why:** the separate output was simply worse. On validation tiles it missed 33.3% of
  flooded ones, against 13.7% for the map.
- **Fix:** count pixels on the flood map. The other output now only helps in training.

---

## Crashes and setup

#### E. PyTorch crashed: `could not create a primitive` ✅
- **What:** training worked, but scoring crashed in the live system.
- **Why:** on this Apple chip, PyTorch's oneDNN version of the LSTM failed when given a
  single river. Training uses batches, so it never showed up there.
- **Fix:** turn oneDNN off in `vdp/enclave.py`. Scores match the other backends to about
  0.0001.
- **Lesson:** test with a batch of one, because that's what a live system does.

#### F. Preparing the images failed: `No such file or directory` ✅
- **What:** cutting the tiles crashed on a missing permanent-water file.
- **Why:** we started before the 733 MB download had finished.
- **Fix:** wait for the download. Nothing was wrong with the code.

#### G. A test failed on correct code ✅
- **What:** the test for a drifting gauge expected a large error by the end of the window.
- **Why:** the drift was still building up when the window ended. The test was too strict.
- **Fix:** corrected the test, not the simulator.

---

## The screen

#### H. The dry demo image looked flooded ✅
- **What:** the CNN marked 37.5% of our "dry" demo tile as flood.
- **Why:** we'd picked `India_136196`, the only dry Indian tile out of 52 that it misreads.
- **Fix:** the demo uses another tile. The misread one **still counts** in the results: it
  is the 1.9% of dry tiles misread.

#### I. The layout was wrong in places ✅
- **What:** the map and side panel were swapped, ledger blocks were cut off, and the bank
  and town labels ran off the edge.
- **Fix:** placed each panel explicitly and moved the labels.

#### J. Figure 1 said "Proposal" while the blocks showed a refusal ✅
- **Why:** the caption there only listened for captions, not for the red "refused" stamp.
- **Fix:** it now shows both.

#### K. Captions changed too fast ✅
- **What:** you couldn't finish reading a caption aloud before the next one came.
- **Why:** each caption had a fixed time, whatever its length.
- **Fix:** the time now depends on the number of words, at about 150 words a minute. We
  also added a Pause button, which works with Space.

#### L. The results page showed `54.733` and `1,000.0` ✅
- **Fix:** rounded them. Three decimals suggested a precision we don't have.

#### M. Our own headline wasn't true ✅
- **What:** the README first said no single failure could cause a false alarm.
- **Why:** a failing gauge still sometimes does.
- **Fix:** it now claims only what the tests show: a faked reading, one dishonest node or
  one person acting alone can't trigger a payout.

---

## Still open

#### N. The CNN misses a third of flooded tiles in India 🔓
- 33.3% missed, against 13.7% on the validation regions. More training images would be
  the first thing to try.

#### O. Older images don't help 🔓
- Past 6 hours, adding the satellite is no better than the gauge alone, and slightly
  worse in our tests. It was often taken before the river spilled. The demo assumes a new
  image every 3 hours, and Sentinel-1 alone takes days.

#### P. The dataset doesn't state a licence ⚠️
- **Workaround:** the images aren't in this repo. The scripts download them from the source.

#### Q. Small windows look cramped ⚠️
- At 1280 pixels wide the scene buttons wrap and the river chart gets squeezed. It fits
  at 1470 and wider. Use full screen.
