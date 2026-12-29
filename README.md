# Verified Disaster Prediction and Automated Mitigation System

A working flood prototype of the patent application of the same name (Graphic Era,
Deemed to be University). It follows one flood warning from the river gauge to the
evacuation alert, and lets you try to break it on the way:

**A faked reading, one dishonest node or one person acting alone cannot trigger a payout.**
A gauge that fails in a convincing way is harder, and [the results](#results) say how much harder.

![A real flood: the score reaches 92.6, funds are released, the alert is sent and the spillway opens](docs/screenshots/real-flood.png)

| Stage | What happens |
|---|---|
| **110** Acquire and sign | Each reading and image is hashed (SHA-256) and signed (ECDSA P-256) where it is captured, then sent over one TLS 1.3 connection |
| **120** Predict | An LSTM reads the river, a CNN reads the satellite radar image, and a fusion layer turns both into a risk score from 0 to 100, which is signed |
| **130** Agree and record | Four nodes check the signature, reach agreement with pBFT and add the score to a hash-linked chain |
| **140** Respond | A smart contract releases funds above 70, and sends alerts and opens the spillway above 85 |

## Video and materials

- **Demo video and supporting files:** https://drive.google.com/drive/folders/1blbGmyvb4umJVq9RqF0UTeluJggF3ODD?usp=drive_link

## Run it

You need Python 3.10 or newer. The trained models are included.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run.py
```

This opens the demo at http://localhost:8100. Press **Play all** for the full
sequence, or pick a scene. **Figure 1 view** shows the same scene on the patent's
block diagram. The first run downloads two satellite images (a few MB); after that
it works offline.

To check everything without the screen:

```bash
.venv/bin/python run.py --check
.venv/bin/python -m pytest
```

## The scenes

| Scene | What goes wrong | What stops it |
|---|---|---|
| Real flood | Nothing | Funds, alert and spillway each fire once |
| Faked reading | A value is changed after signing | The gateway rejects it, so the AI never sees it |
| Broken sensor | A genuine, signed gauge reports a flood that is not there | A fresh satellite image disagrees and the score stays down |
| Dishonest node | One of four ledger nodes votes for a forged record | The other three outvote it |
| Lone rule change | One person tries to lower the payout threshold | The ledger needs three signatures |
| Edited history | An old score is rewritten on one node | The hash chain breaks at that block, and the other copies agree |

<table>
<tr>
<td width="50%"><b>Faked reading: rejected at the gateway</b><br><img src="docs/screenshots/faked-reading.png" alt="A changed reading is rejected because its hash no longer matches"></td>
<td width="50%"><b>Broken sensor: 63.2 with the satellite, 84.7 without</b><br><img src="docs/screenshots/broken-sensor.png" alt="A failing gauge reports a flood, but the satellite keeps the score below 70"></td>
</tr>
<tr>
<td width="50%"><b>Dishonest node: outvoted 3 to 1</b><br><img src="docs/screenshots/dishonest-node.png" alt="One node casts a forged vote and the other three agree"></td>
<td width="50%"><b>Lone rule change: refused by every node</b><br><img src="docs/screenshots/lone-rule-change.png" alt="One signature out of three is not enough to change a rule"></td>
</tr>
<tr>
<td width="50%"><b>Edited history: the chain breaks at block 2</b><br><img src="docs/screenshots/edited-history.png" alt="An edited score no longer matches its block hash"></td>
<td width="50%"><b>Figure 1 view: the patent's diagram, live</b><br><img src="docs/screenshots/figure-1-view.png" alt="The blocks of Figure 1 light up as an evacuation alert is sent"></td>
</tr>
</table>

[CLAIMS.md](CLAIMS.md) links each patent claim to its code and tests.
[what_we_did_&_why.md](what_we_did_&_why.md) explains the decisions, and
[bug_debug.md](bug_debug.md) lists what broke and how we fixed it.

## What is real and what is simulated

| Real | Simulated |
|---|---|
| Hashes, signatures and TLS 1.3 | River gauge and soil sensor data |
| Trained CNN and LSTM | Secure enclave and trusted execution hardware |
| Radar images (Sentinel-1) | Which image goes with which river |
| pBFT voting, hash chain and threshold rules | The network between nodes (they share one process) |
| | SMS, bank and spillway: recorded, never sent |

## Results

Test images are from India, which the CNN and the fusion layer never saw in training.
Rivers and sensor faults are simulated, so these numbers show how the method behaves.
They are not field accuracy.

**Whole events.** 1,000 real floods and 1,000 gauges that fail slowly in a flood-like way, each
followed for 8 hours with a new satellite image every 3 hours:

| | Sensor alone | With satellite |
|---|---|---|
| Real floods caught (score crossed 70) | 97% | 97% |
| False alarms (score crossed 70) | 55% | **28%** |
| False evacuations (score crossed 85) | 29% | 8% |
| Telling the two apart (AUC, 1.0 is perfect) | 0.90 | 0.96 |

The satellite roughly halves false alarms from this kind of fault. It does not remove them.

**Single moments, by image age.** When the gauge already reads above bankfull:

| Image age | Sensor alone (AUC) | With satellite (AUC) |
|---|---|---|
| 0 to 3 h | 0.89 | 0.91 |
| 3 to 6 h | 0.88 | 0.89 |
| 6 to 12 h | 0.88 | 0.86 |
| 12 to 72 h | 0.89 | 0.89 |

A single fresh image helps only a little, and one over 6 hours old does not help at all,
because it was often taken before the river spilled. The gain above comes from images
that keep arriving.

**Reading radar images.** On 245 tiles from India the CNN separates flooded from dry
with an AUC of 0.96. Its outlines are rougher (IoU 0.45), and it misses 33% of
flooded tiles. Many of the dry tiles are hills, which makes the first number easier to reach.

**One connection.** Keeping one TLS 1.3 connection open takes 65% less time per message
than reconnecting each time, over an emulated 50 ms round trip.

**How the tests were run.** Fusion results are averages over three training seeds. Design
choices were made on Spain and Nigeria. India was scored more than once: an early run
exposed an unrealistic pattern in the simulated faults, which was fixed before the final
run reported here.

## Limits

- **The scenes are examples.** Their rivers and images were picked by hand to show one
  thing clearly. The tables above say how often it works.
- **The satellite must be recent.** Sentinel-1 passes over a place every several days, so
  an image under three hours old would often need other sources.
- **The river data is simulated**, including the ways a gauge can fail. Real gauges
  will behave differently.
- **Normal rivers are barely tested.** Only 14 of the 1,611 tiles show a normal river
  with no flood.
- **Four nodes tolerate one dishonest node.** With two, the ledger stops instead of
  recording something false.
- **Not covered:** the patent's earthquake example, seismic sensors, and thresholds the
  AI adjusts by itself.

## Retrain it

```bash
.venv/bin/python scripts/download_data.py       # 733 MB
.venv/bin/python scripts/prepare_data.py
.venv/bin/python scripts/train_cnn.py
.venv/bin/python scripts/train_fusion.py --final
.venv/bin/python scripts/measure_network.py
```

## Data

Radar images and flood labels: Bonafilia, D., Tellman, B., Anderson, T., Issenberg, E.,
"Sen1Floods11: a georeferenced dataset to train and test deep learning flood algorithms
for Sentinel-1", CVPR Workshops, 2020. The dataset files are not included here because
its repository states no licence. The scripts download them from the source. Two of the
images appear in small in the screenshots above.
