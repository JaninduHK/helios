"""Quick check: read the simulator, set a 60 % limit, read again."""
import time
from pymodbus.client import ModbusTcpClient

c = ModbusTcpClient("127.0.0.1", port=5020)
c.connect()
def rd(addr, n):
    r = c.read_holding_registers(addr, count=n, slave=1)
    assert not r.isError(), r
    return r.registers

print("marker:", [hex(x) for x in rd(40000, 2)])
print("model 1 header:", rd(40002, 2))
sn = rd(40002 + 2 + 48, 16)
print("serial:", b"".join(x.to_bytes(2, "big") for x in sn).rstrip(b"\x00").decode())
m103 = 40002 + 2 + 66
print("model 103 header:", rd(m103, 2))
m123 = m103 + 2 + 50
print("model 123 header:", rd(m123, 2))
time.sleep(2)
print("W before:", rd(m103 + 2 + 12, 1))
c.write_register(m123 + 2 + 3, 60, slave=1)   # WMaxLimPct = 60
c.write_register(m123 + 2 + 7, 1, slave=1)    # WMaxLim_Ena = 1
time.sleep(6)
print("W after 60% limit:", rd(m103 + 2 + 12, 1), "limit reg:", rd(m123 + 2 + 3, 1))
print("end marker:", [hex(x) for x in rd(m123 + 2 + 24, 2)])
c.close()
