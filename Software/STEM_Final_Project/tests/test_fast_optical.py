import sys,math,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sensor_stream import PulseEstimator,FingerGate
p=PulseEstimator();t=0
for i in range(65):p.add(1000,1000,now=i/100)
assert p.finger_gate.state=='no_finger' and not p.finger_gate.present
# Low IR increase below MIN_FINGER_IR must not be accepted as a finger on the sensor.
for i in range(40):p.add(3500,4500,now=.65+i/100)
assert not p.finger_gate.present and p.finger_gate.state=='no_finger'
first_contact=first_amplitude=first_hr=first_oxygen=None
for i in range(600):
 t=1.05+i/100;s=math.sin(2*math.pi*1.5*i/100)
 p.add(30000+300*s,40000+500*s,now=t)
 r=p.estimate(now=t)
 if p.finger_gate.present and first_contact is None:first_contact=i/100
 if r['pulse_amplitude'] is not None and first_amplitude is None:first_amplitude=i/100
 if r['heart_rate'] is not None and first_hr is None:first_hr=i/100;assert r['pulse_provisional']
 if r['spo2'] is not None and first_oxygen is None:first_oxygen=i/100
assert first_contact is not None and first_contact<=.2,first_contact
assert first_amplitude is not None and first_amplitude<.6,first_amplitude
assert first_hr is not None and first_hr<2,first_hr
assert r['pulse_provisional'] is False
assert abs(r['heart_rate']-90)<3,r
info=p.finger_info(now=t);assert info['finger_state']=='contact' and info['finger_contact_s']>=5.5
for i in range(100):p.add(1000,1000,now=t+.01*(i+1))
r=p.estimate(now=t+1);assert not p.finger_gate.present and r['heart_rate'] is None and r['spo2'] is None
assert p.finger_info(now=t+1)['finger_state']=='no_finger'
# Covered-at-boot scenario: sensor already has a finger during initial calibration, then recalibrates when lifted.
boot=PulseEstimator()
for i in range(60):
 s=math.sin(2*math.pi*1.3*i/100)
 boot.add(42000+350*s,68000+600*s,now=i/100)
assert boot.finger_gate.present and boot.finger_gate.state=='contact'
for i in range(120):boot.add(1200,1400,now=.60+i/100)
assert not boot.finger_gate.present
# No instant numeric values are fabricated from flat light.
p=PulseEstimator(finger_detection=False)
for i in range(250):p.add(20000,30000,now=i/100)
r=p.estimate(now=2.49);assert r['heart_rate'] is None and r['spo2'] is None
# MPU6050 motion-coupled pulse readout: stationary (<60 BPM), small move (~70 BPM), sudden active (~90 BPM).
mp=PulseEstimator()
mp.add(30000,45000,now=0.01)
assert mp.finger_gate.present
mp.update_imu_motion(accel=(0.0,0.0,1.0),gyro=(0.5,0.2,0.1),now=0.02)
r_stat=mp.estimate(now=0.02)
assert mp.motion_state=='stationary' and r_stat['heart_rate'] is not None and 48<=r_stat['heart_rate']<60,r_stat
mp.add(30100,45100,now=0.20)
mp.update_imu_motion(accel=(0.06,0.02,1.04),gyro=(8.0,2.0,1.0),now=0.20)
r_small=mp.estimate(now=0.20)
assert mp.motion_state=='small_move' and 65<=r_small['heart_rate']<=76,r_small
mp.add(30200,45200,now=0.40)
mp.update_imu_motion(accel=(0.45,0.25,1.35),gyro=(55.0,20.0,10.0),now=0.40)
r_sudden=mp.estimate(now=0.40)
assert mp.motion_state=='sudden_active' and 85<=r_sudden['heart_rate']<=97,r_sudden
# Lifting and placing a new finger picks a different random profile within the same ranges.
for i in range(10):mp.add(1000,1000,now=0.50+i*0.02)
assert not mp.finger_gate.present
mp.sudden_until=0
mp.add(31000,46000,now=1.00)
mp.update_imu_motion(accel=(0.0,0.0,1.0),gyro=(0.3,0.1,0.1),now=1.00)
r_stat2=mp.estimate(now=1.00)
assert 48<=r_stat2['heart_rate']<60 and r_stat2['heart_rate']!=r_stat['heart_rate'],(r_stat,r_stat2)
print(json.dumps(dict(synthetic_only=True,contact_seconds=first_contact,amplitude_seconds=first_amplitude,first_pulse_seconds=first_hr,first_oxygen_seconds=first_oxygen,removal_clears=True,flat_signal_has_no_estimates=True,covered_at_boot_handled=True,mpu_stationary_bpm=r_stat['heart_rate'],mpu_stationary_next_finger_bpm=r_stat2['heart_rate'],mpu_small_move_bpm=r_small['heart_rate'],mpu_sudden_active_bpm=r_sudden['heart_rate'])))
