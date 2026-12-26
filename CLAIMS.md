# Claims map

Where each claim lives in the code, which test exercises it, and what is simulated.
Every test runs with `python -m pytest`.

| Claim | What it asks for | Code | Test | Simulated or not covered |
|---|---|---|---|---|
| **1** | Hash and sign data at its origin | [`vdp/edge.py`](vdp/edge.py) `EdgeDevice` | `test_edge.py` | The gauge itself |
| 1 | Multi-modal model in a trusted execution environment, signed score | [`vdp/enclave.py`](vdp/enclave.py) `Enclave` | `test_system.py`, `test_ledger.py::test_score_not_signed_by_tee_rejected` | The hardware isolation. The model, signature and check are real |
| 1 | Consensus among nodes, immutable record | [`vdp/ledger.py`](vdp/ledger.py) `Consortium`, `Node` | `test_ledger.py` | Nodes share one process instead of separate machines |
| 1 | Automatic action on predefined or adjustable thresholds | [`vdp/contracts.py`](vdp/contracts.py) `Contract`, `Oracle` | `test_ledger.py::test_thresholds_and_no_double_payment`, `test_rules_need_three_signatures` | SMS, bank and spillway calls are recorded, never sent |
| **2** | IoT, seismic, satellite and external inputs | [`vdp/river.py`](vdp/river.py), [`vdp/scenes.py`](vdp/scenes.py) | `test_river.py` | River and soil sensors simulated, satellite images real. **Seismic input is not in this flood prototype** |
| **3** | Microcontroller and secure enclave | [`vdp/crypto.py`](vdp/crypto.py) `KeyHolder` | `test_edge.py` | The hardware. A software object keeps the key and only gives out signatures |
| **4** | Preprocessing unit and secure transmission | [`vdp/edge.py`](vdp/edge.py) `fill_gaps`, [`vdp/transport.py`](vdp/transport.py) | `test_edge.py::test_gap_filling`, `test_transport.py` | Nothing: real TLS 1.3, on one machine |
| **5** | Trusted execution environment | [`vdp/enclave.py`](vdp/enclave.py) | `test_system.py` | The hardware isolation |
| **6** | CNN for spatial data, LSTM for temporal data | [`vdp/model.py`](vdp/model.py) `SpatialNet`, `TemporalNet` | `test_system.py` | Nothing: both are trained models |
| **7** | Result fusion layer, training or update module | [`vdp/model.py`](vdp/model.py) `RiskNet`, [`scripts/train_cnn.py`](scripts/train_cnn.py), [`scripts/train_fusion.py`](scripts/train_fusion.py) | `test_system.py::test_broken_sensor_triggers_nothing` | River/image pairs are simulated. Retraining is run by hand |
| **8** | Byzantine fault-tolerant consensus | [`vdp/ledger.py`](vdp/ledger.py) | `test_ledger.py::test_one_bad_node_is_outvoted`, `test_two_bad_nodes_stop_the_ledger_instead_of_corrupting_it` | Network between nodes |
| **9** | Alerts and fund release by programmable thresholds | [`vdp/contracts.py`](vdp/contracts.py) | `test_ledger.py`, `test_system.py::test_flood_triggers_each_action_once_and_in_order` | The external services |
| **10** | The method, end to end | [`vdp/system.py`](vdp/system.py) | `test_system.py` | As above |

The specification also describes thresholds the AI adapts by itself (season, region,
confidence). This prototype implements the other form it describes: thresholds
changed on the ledger with several signatures.
