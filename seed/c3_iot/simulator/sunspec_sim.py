"""
SunSpec inverter simulator (Modbus TCP or RTU) for the IoT component.

It imitates a 5 kW three-phase inverter:
  - SunSpec map starting at register 40000 ("SunS" marker)
  - Model 1   (Common):           manufacturer, model, serial number
  - Model 103 (3-phase inverter): AC power, voltage, frequency, DC values, state
  - Model 123 (Immediate controls): WMaxLimPct / WMaxLim_Ena (the curtailment limit)
Every second it recalculates output: min(sun power, limit) and updates the registers.

Run over TCP (no RS-485 hardware needed):
    python sunspec_sim.py --tcp --port 5020
Run over RS-485 with a USB-to-RS-485 adapter:
    python sunspec_sim.py --serial COM5          (Windows)  or  /dev/ttyUSB0 (Linux)
Requires pymodbus 3.8:  pip install "pymodbus[serial]==3.8.6"
(newer 3.9+ releases changed this API; keep 3.8.6 for this script).
"""
import argparse, asyncio, math, time, logging
from pymodbus.datastore import ModbusSequentialDataBlock, ModbusSlaveContext, ModbusServerContext
from pymodbus.server import StartAsyncTcpServer, StartAsyncSerialServer

BASE = 40000          # protocol address of "SunS"
UNIT_ID = 1           # Modbus unit (slave) id
RATED_W = 5000        # inverter rating
SERIAL_NO = "SIM-INV-0001"

# ---- register layout (offsets from BASE) -----------------------------------
M1 = BASE + 2         # Model 1 header (ID, L)
M1_LEN = 66
M103 = M1 + 2 + M1_LEN
M103_LEN = 50
M123 = M103 + 2 + M103_LEN
M123_LEN = 24
END = M123 + 2 + M123_LEN
TOTAL = END + 2 - BASE

# point offsets inside the model body (after the 2-register header)
P103 = dict(A=0, PhVphA=8, V_SF=11, W=12, W_SF=13, Hz=14, Hz_SF=15, DCA=25, DCA_SF=26, DCV=27, DCV_SF=28, St=36)
P123 = dict(WMaxLimPct=3, WMaxLimPct_RvrtTms=5, WMaxLimPct_RmpTms=6, WMaxLim_Ena=7, WMaxLimPct_SF=21)

def text_regs(s, n):
    b = s.encode().ljust(n * 2, b"\x00")[: n * 2]
    return [(b[i] << 8) | b[i + 1] for i in range(0, len(b), 2)]

def build_map():
    r = [0] * TOTAL
    def put(addr, vals):
        for i, v in enumerate(vals):
            r[addr - BASE + i] = v & 0xFFFF
    put(BASE, [0x5375, 0x6E53])                       # "SunS"
    put(M1, [1, M1_LEN])
    put(M1 + 2, text_regs("SLIIT-RP", 16))             # Mn  (manufacturer)
    put(M1 + 18, text_regs("SIM-5K-3P", 16))           # Md  (model)
    put(M1 + 50, text_regs(SERIAL_NO, 16))             # SN  (serial number)
    put(M1 + 66, [UNIT_ID])                            # DA  (device address)
    put(M103, [103, M103_LEN])
    put(M123, [123, M123_LEN])
    b123 = M123 + 2
    put(b123 + P123["WMaxLimPct"], [100])              # 100 %
    put(b123 + P123["WMaxLim_Ena"], [0])               # limit disabled
    put(b123 + P123["WMaxLimPct_SF"], [0])             # scale factor 10^0
    put(END, [0xFFFF, 0])                              # end marker
    return r

def sun_watts():
    """Simple daytime curve for Sri Lanka time: 0 at 06:00 and 18:00, peak at 12:00."""
    t = time.localtime()
    h = t.tm_hour + t.tm_min / 60
    if 6 <= h <= 18:
        return RATED_W * 0.9 * math.sin(math.pi * (h - 6) / 12)
    return 0.0

async def update_loop(ctx, demo_sun):
    dev = ctx[UNIT_ID]
    get = lambda addr, n: dev.getValues(3, addr, n)          # protocol addresses
    put = lambda addr, vals: dev.setValues(3, addr, vals)
    b103, b123 = M103 + 2, M123 + 2
    output = 0.0
    while True:
        regs = get(b123, M123_LEN)
        lim_pct = regs[P123["WMaxLimPct"]]
        enabled = regs[P123["WMaxLim_Ena"]] == 1
        avail = demo_sun if demo_sun is not None else sun_watts()
        target = min(avail, RATED_W * lim_pct / 100) if enabled else avail
        output += (target - output) * 0.5             # smooth change, like a real ramp
        w = int(round(output))
        dc_v, dc_a = 380.0, (w / 0.97) / 380.0 if w > 0 else 0.0
        put(b103 + P103["W"], [w])
        put(b103 + P103["W_SF"], [0])
        put(b103 + P103["PhVphA"], [2300]); put(b103 + P103["V_SF"], [0xFFFF])  # 230.0 V
        put(b103 + P103["Hz"], [5000]); put(b103 + P103["Hz_SF"], [0xFFFE])     # 50.00 Hz
        put(b103 + P103["DCV"], [int(dc_v * 10)]); put(b103 + P103["DCV_SF"], [0xFFFF])
        put(b103 + P103["DCA"], [int(dc_a * 100)]); put(b103 + P103["DCA_SF"], [0xFFFE])
        put(b103 + P103["St"], [4 if w > 0 else 2])  # 4 = MPPT (producing), 2 = sleeping
        logging.info("sun=%5.0f W  limit=%3d%% (%s)  output=%5d W", avail, lim_pct, "on" if enabled else "off", w)
        await asyncio.sleep(1)

async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tcp", action="store_true")
    ap.add_argument("--port", type=int, default=5020)
    ap.add_argument("--serial", help="serial port for RTU, e.g. COM5 or /dev/ttyUSB0")
    ap.add_argument("--baud", type=int, default=9600)
    ap.add_argument("--demo-sun", type=float, help="fixed available solar power in W (e.g. 4500) for indoor demos")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    # pymodbus adds 1 to the requested address internally, so the block starts at BASE + 1
    block = ModbusSequentialDataBlock(BASE + 1, build_map())
    ctx = ModbusServerContext(slaves={UNIT_ID: ModbusSlaveContext(hr=block)}, single=False)
    asyncio.create_task(update_loop(ctx, a.demo_sun))
    if a.serial:
        await StartAsyncSerialServer(ctx, port=a.serial, baudrate=a.baud, bytesize=8, parity="N", stopbits=1)
    else:
        await StartAsyncTcpServer(ctx, address=("0.0.0.0", a.port))

if __name__ == "__main__":
    asyncio.run(main())
