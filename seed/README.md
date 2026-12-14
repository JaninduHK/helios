# Seed code (earlier prototypes)

Tested prototypes made before the monorepo. Port them into their proper folders as the backlog says;
do not run services from here.

| Folder | What | Status | Ported by |
|---|---|---|---|
| `c3_iot/` | SunSpec simulator, cert script, Mosquitto + ACLs, registry API, command signing, MQTT bridge, ESP32 firmware | Cloud side and simulator tested end to end; firmware **not compiled yet** | F2, S1, P2, P3, C3-1 |
| `c4_battery/` | Battery simulator, LP scheduler (Pyomo + HiGHS), strategies, comparison script | Tested on 60 simulated days | C4-1 |
| `data_scripts/` | `pucsl_gendata.py` (PUCSL GenData 15-min dispatch), `fetch_inputs.py` (Open-Meteo, calendar, training table) | Downloader used on real data; fetcher tested against mock services only | P1 |

Notes:
- `c3_iot/simulator` needs `pymodbus[serial]==3.8.6` (newer versions changed the API).
- `c4_battery/config.py` values marked ILLUSTRATIVE are placeholders.
