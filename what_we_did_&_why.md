# What we did & why

The story of this prototype: what we built, why we built it that way, and what
we tried that didn't make it. Written so future-us, a teammate or a patent
examiner can follow along without reading the code first.

**Companion docs:**
- [`README.md`](README.md): how to run it, the results and the limits
- [`CLAIMS.md`](CLAIMS.md): each patent claim, its code, its test, and what's simulated
- [`bug_debug.md`](bug_debug.md): everything that broke and how we fixed it

### Where we're at

| Step | What | Status |
|---|---|---|
| 0 | Read the patent, pick the scenario and the data | ✅ Done |
| 1 | Signing, ledger, consensus and rules | ✅ Done |
| 2 | River simulator and satellite tiles | ✅ Done |
| 3 | CNN, LSTM and fusion | ✅ Trained and tested on India |
| 4 | The network measurement | ✅ Done, distance emulated |
| 5 | The live screen and six scenes | ✅ Done |
| – | Earthquake example, seismic sensors, thresholds the AI adjusts itself | ❌ Not in this prototype |

---

## What this thing is supposed to do

Flood warnings fail in two ways. Either nobody trusts the data, or everybody
trusts it and the response still takes days. The patent joins four stages to deal
with both: check the data where it's captured (110), predict the risk (120), record
it so nobody can quietly change it (130), and act on it automatically (140).

So the goal was: **run one flood warning through all four stages, then try to break
each one.** Anyone can show a system working. Showing what happens when
someone fakes a reading or bribes a node says a lot more.

---

## Step 0: decisions before code

| Decision | Why |
|---|---|
| **Flood only**, with fund release included | One scenario done properly covers all four stages. Earthquake would need different sensors and models |
| **Real satellite images, simulated rivers** | Real images make the AI's job real. We don't have river gauge records matching the same floods, so we simulate those and say so |
| **Sen1Floods11** as the dataset | It's Sentinel-1 radar, the satellite the specification names, with floods labelled by hand. Radar also sees through cloud, which matters in a flood |
| **Never train on India** | We keep all 245 Indian tiles for testing. A model that has seen the place already isn't being tested |
| **Software in place of special hardware** | The signatures and checks are real. The chip that would guard the keys isn't, and the screen says so |
| **Runs offline on a laptop** | An examiner shouldn't need a GPU, an account or our help. Trained models are included |
| **Fixed random seeds** | The same scene gives the same scores each time, so anyone can check what they see |

---

## Step 1: trust first, AI later

We built the signing, ledger and rules before any AI, because they're either right
or wrong and quick to test.

- **Hash, then sign, at the gauge** (SHA-256 and ECDSA P-256). Change one digit
  afterwards and the hash no longer matches. Each message also has a sequence number,
  so replaying an old one fails too.
- **pBFT with four nodes.** Four is the smallest group that can survive one liar. Each
  record needs three matching votes. If the leading node misbehaves, the next takes over.
- **A hash-linked chain.** Each block holds the hash of the one before it, so editing
  an old block breaks the chain exactly there.
- **The AI signs its score,** along with a fingerprint of the model. Nodes refuse any
  score that isn't signed, so nobody can skip the AI and write their own number.
- **Rules need three of four signatures.** Money moves without a person approving each
  payment, so the protection has to be on *changing the rules*.
- **Each action fires once per incident.** A score that stays above 70 for hours must
  not pay out every half hour.

---

## Step 2: making the data

**Rivers.** The simulator makes calm rivers, heavy rain and floods, plus gauges that
spike, stick high, stick low or drift upwards. The drift is the nasty one: it looks
almost exactly like a real flood. Local rain sometimes comes without a flood, and some
floods come from rain far upstream, so soil moisture alone can't give the answer away.

**Images.** We cut 446 radar images into 1,611 tiles of 256×256, the size in the
specification. The labels mark *all* water, including rivers that are always there, so
we subtract permanent water using a map that comes with the dataset. Otherwise every
normal river would look like a flood.

**Pairing.** Which image goes with which river is simulated. Water shows upstream about
3 hours before it reaches the gauge, so a fresh image can confirm a flood early and an
old one may show nothing. The model is told how old the image is.

---

## Step 3: the AI

| Part | What we used | Why |
|---|---|---|
| Satellite | ResNet-18, pretrained, with a small decoder that draws the flood map | Only 1,181 training tiles, so starting from scratch made no sense. A map also shows *where* the model sees water |
| River | LSTM over the last 12 hours | The shape of the rise matters, not just the level. It predicts the next 6 hours |
| Fusion | A small network on top of both, giving 0–100 | This is what lets one source overrule the other |
| Comparison | The same LSTM with no satellite | Without it we couldn't say what the satellite adds |

**70 and 85 mean something.** The training target puts 70 just over the point where the
river spills, and 85 about 17% above it.

### What we tried and dropped

- **Giving fusion the CNN's 32-number summary.** With so few tiles it memorised them and
  did worse on new regions. Now it gets one number: how much of the tile is flooded.
- **A separate output that predicts the flooded share.** Counting pixels on the flood map
  was better at telling flooded from dry (AUC 0.985 against 0.964), so we count pixels.
- **Training fusion from scratch.** It learned the river part worse than the plain river
  model did. Now it starts from the trained river LSTM and only has to learn the image.

### Measuring it fairly

Both versions get the same rivers, the same extra training and three random seeds, and
we report averages. Design choices were made on Spain and Nigeria.

We first scored single moments, and the satellite helped only a little. But the real
system watches a flood for hours and keeps getting new images, so we added a second
measure that follows whole events for 8 hours. There, false alarms from slowly failing
gauges fell from 55% to 28%. **Both measures are in the README**, because showing only
the flattering one would be cheating.

---

## Step 4: one connection or many?

The patent keeps one secure connection open instead of reconnecting for each message.
Everything here runs on one laptop, where distance is zero, so we added a relay that
delays traffic like a real link. Result: about 65% less time per message at 20, 50 and
100 ms round trips.

---

## Step 5: the screen

- **Control room** is the main view: river, score, satellite image and the four stages.
- **Figure 1 view** shows the same scene on the patent's own block diagram, with the
  blocks lighting up. It's the quickest way to match the demo to the claims.
- **The page only plays back what happened.** Each scene runs through the real pipeline
  first. The scores, hashes and votes on screen come from that run.
- **"Sensor alone would say…"** sits under the score, so you can see what the satellite
  changed.
- **In the broken sensor scene the map stays calm** while the gauge climbs, because the
  river isn't really rising.
- **Captions stay long enough to read aloud,** and Space pauses.

The broken sensor scene isn't a lucky pick. We ran 100 random failing gauges. The gauge
alone crossed 70 in 39 of them, and the scene uses the middle case of those 39. With the
satellite, 12 of the 100 still crossed 70, so the closing caption says it doesn't always
work.

---

## What we'd do next

1. Use real gauge records from real floods, matched to images of the same place.
2. Train on more images. Missing a third of flooded Indian tiles isn't good enough.
3. Test ordinary rivers properly. Only 14 of the 1,611 tiles show one without a flood.
4. Run the four nodes on four machines, and the AI inside real secure hardware.
5. Add the earthquake example and seismic sensors.
