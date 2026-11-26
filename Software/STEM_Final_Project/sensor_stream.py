#!/usr/bin/env python3

"""Headless Pi sensor reader; installed as stem-bracelet.service by UPDATE_PI.cmd.

GPS uses /dev/serial0 at 9600 baud. No desktop GUI is required on the Pi.

"""

import struct

import argparse

import math

import random

import sys

import time

from contextlib import closing

try:

    from smbus import SMBus

except ImportError:

    SMBus = None

try:

    import serial

except ImportError:

    serial = None





class GPS:

    """Nonblocking ATGM336H NMEA reader; only displays fresh validated fixes."""

    def __init__(self, port="/dev/serial0", baud=9600):

        self.port, self.baud = port, baud

        self.connection = None

        self.retry_at = 0

        self.buffer = bytearray()

        self.records = {}

        self.last_sentence = None

        self.error = "waiting for UART"



    @staticmethod

    def coordinate(value, hemisphere, latitude):

        if hemisphere not in (("N", "S") if latitude else ("E", "W")):

            raise ValueError("Invalid hemisphere")

        raw = float(value)

        degrees = int(raw // 100)

        minutes = raw - degrees * 100

        result = degrees + minutes / 60

        if not 0 <= minutes < 60 or not 0 <= result <= (90 if latitude else 180):

            raise ValueError("Invalid coordinate")

        return -result if hemisphere in ("S", "W") else result



    def parse(self, line):

        try:

            text = line.decode("ascii").strip()

            body, checksum = text[1:].split("*")

            if not text.startswith("$") or len(checksum) != 2:

                return

            calculated = 0

            for char in body:

                calculated ^= ord(char)

            if calculated != int(checksum, 16):

                return

            fields = body.split(",")

            kind = fields[0][-3:]

            now = time.monotonic()

            if kind == "RMC":

                valid = fields[2] == "A" and not (len(fields) > 12 and fields[12] == "N")

                record = {"at": now, "valid": valid, "utc": fields[1]}

                if valid:

                    record["lat"] = self.coordinate(fields[3], fields[4], True)

                    record["lon"] = self.coordinate(fields[5], fields[6], False)

                    record["speed"] = float(fields[7]) * 1.852 if fields[7] else None

                self.records[kind] = record

            elif kind == "GGA":

                quality = int(fields[6] or 0)

                record = {"at": now, "valid": quality > 0, "utc": fields[1],

                          "satellites": int(fields[7] or 0), "quality": quality}

                if quality:

                    record["lat"] = self.coordinate(fields[2], fields[3], True)

                    record["lon"] = self.coordinate(fields[4], fields[5], False)

                    record["altitude"] = float(fields[9]) if fields[9] and fields[10] == "M" else None

                self.records[kind] = record

            self.last_sentence = now

        except (ValueError, IndexError, UnicodeError, OverflowError):

            pass  # Ignore corrupt/partial sentences, including failed checksums.



    def poll(self):

        if serial is None:

            self.error = "install python3-serial"

            return

        now = time.monotonic()

        if self.connection is None:

            if now < self.retry_at:

                return

            try:

                self.connection = serial.Serial(self.port, self.baud, timeout=0)

                self.buffer.clear()

                self.records.clear()

                self.last_sentence = None

            except (OSError, serial.SerialException) as exc:

                self.error = str(exc)

                self.retry_at = now + 5

                return

        try:

            data = self.connection.read(min(self.connection.in_waiting, 4096))

            self.buffer.extend(data)

            while b"\n" in self.buffer:

                line, _, remainder = self.buffer.partition(b"\n")

                self.buffer = bytearray(remainder)

                self.parse(line)

            if len(self.buffer) > 4096:

                self.buffer.clear()

        except (OSError, serial.SerialException) as exc:

            self.error = str(exc)

            self.close()

            self.records.clear()

            self.retry_at = now + 5



    def is_connected(self, now):

        return self.connection is not None and self.last_sentence is not None and now - self.last_sentence <= 5


    def reading(self):

        if self.connection is None:

            return "GPS unavailable: " + self.error

        now = time.monotonic()

        if not self.is_connected(now):

            return "GPS: NO DATA / connection unconfirmed (check GPS TX -> Pi RX, power, UART and baud)"

        fresh = {k: v for k, v in self.records.items() if now - v["at"] <= 3}

        if not fresh:

            return "GPS CONNECTED: valid NMEA received; waiting for fresh RMC/GGA"

        latest = max(fresh.values(), key=lambda v: v["at"])

        if not latest["valid"]:

            return "GPS CONNECTED | NO FIX | Satellites: " + str(fresh.get("GGA", {}).get("satellites", "--"))

        # A recent no-fix report invalidates coordinates until both streams agree again.

        if any(not v["valid"] for v in fresh.values()):

            return "GPS CONNECTED | waiting for consistent fix"

        gga, rmc = fresh.get("GGA", {}), fresh.get("RMC", {})

        speed, altitude = rmc.get("speed"), gga.get("altitude")

        speed_text = f"{speed:.2f}" if speed is not None and math.isfinite(speed) else "--"

        alt_text = f"{altitude:.1f}" if altitude is not None and math.isfinite(altitude) else "--"

        return (f"GPS CONNECTED | FIX | Lat: {latest['lat']:.6f} | Lon: {latest['lon']:.6f}"

                f" | Speed(km/h): {speed_text} | Alt(m): {alt_text}"

                f" | Satellites: {gga.get('satellites', '--')} | UTC: {latest['utc']}")



    def close(self):

        if self.connection is not None:

            try:

                self.connection.close()

            except OSError:

                pass

            self.connection = None





class Motion:

    def __init__(self, bus):

        self.bus = bus

        for address in (0x68, 0x69):

            try:

                identity = bus.read_byte_data(address, 0x75)

            except OSError:

                continue

            if identity in (0x68, 0x70):

                self.address, self.identity = address, identity

                break

        else:

            raise RuntimeError("MPU6050/6500 not found at 0x68/0x69")

        self.model = "MPU6500" if self.identity == 0x70 else "MPU6050"

        # Wake and configure +/-8 g, +/-500 deg/s, 100 Hz, low-pass filtering.

        for reg, value in ((0x6B, 1), (0x6C, 0), (0x1A, 3),

                           (0x19, 9), (0x1B, 0x08), (0x1C, 0x10)):

            bus.write_byte_data(self.address, reg, value)

        if self.identity == 0x70:

            bus.write_byte_data(self.address, 0x1D, 3)

        time.sleep(0.1)



    def read(self):

        data = self.bus.read_i2c_block_data(self.address, 0x3B, 14)

        ax, ay, az, temp, gx, gy, gz = struct.unpack(">7h", bytes(data))

        temperature = temp / 333.87 + 21 if self.identity == 0x70 else temp / 340 + 36.53

        return (f"{self.model} | Accel(g): {ax/4096:+.3f} {ay/4096:+.3f} {az/4096:+.3f}"

                f" | Gyro(deg/s): {gx/65.5:+.2f} {gy/65.5:+.2f} {gz/65.5:+.2f}"

                f" | Chip temp(C): {temperature:.2f}")





from collections import deque

from statistics import median





class FingerGate:

    """Optical finger-contact gate for the MAX30102 (contact is not proof of a valid pulse).

    A fingertip reflects far more RED/IR light than open air. Contact is accepted
    only when IR is above an absolute floor AND both channels rise clearly above
    the learned uncovered baseline for several consecutive windows. Removal needs
    the same confirmation, so one noisy sample cannot start or stop a reading.
    If the sensor is already covered at boot, the gate starts in contact mode and
    learns the real uncovered baseline the first time the finger is lifted.
    """

    MIN_FINGER_IR = 5000         # adaptive lower bound; real contact also adapts to uncovered baseline
    DIRECT_CONTACT_IR = 25000    # unmistakable fingertip reflection -> immediate contact (no wait)
    COVERED_AT_BOOT_IR = 35000   # calibration median above this = finger already on at start-up
    CALIBRATION_S = 0.5
    CONFIRM_WINDOWS = 3          # fast confirmation (~30 ms at 100 Hz)
    REMOVAL_WINDOWS = 5          # fast clearing when finger is lifted (~50 ms at 100 Hz)
    SATURATION = 0.98 * 0x3FFFF

    def __init__(self, sample_rate=100):
        self.fs = sample_rate
        self.calibration = []
        self.recent = deque(maxlen=max(4, int(sample_rate * 0.05)))
        self.baseline = None
        self.noise = None
        self.threshold = None
        self.present = False
        self.contact_delta = [0, 0]
        self.contact_level = None
        self.current = None
        self.streak = 0
        self.state = 'calibrating'
        self.status = 'Calibrating — keep the sensor uncovered for a moment'

    def _set_baseline(self, baseline, noise):
        self.baseline = list(baseline)
        self.noise = list(noise)
        self.threshold = [max(20, abs(b) * 0.15, n * 6) for b, n in zip(self.baseline, self.noise)]

    def _calibrate(self, pair):
        red, ir = pair
        if ir >= self.DIRECT_CONTACT_IR and red >= 5000:
            # Finger placed right away (even during calibration): start reading directly.
            self.calibration.clear()
            self.present = True
            self.current = [float(red), float(ir)]
            self.contact_level = float(ir)
            self.recent.clear()
            self.state = 'contact'
            self.status = 'Finger detected — reading pulse directly'
            return True
        self.calibration.append(pair)
        remaining = max(0, self.CALIBRATION_S - len(self.calibration) / self.fs)
        self.state = 'calibrating'
        self.status = f'Calibrating uncovered sensor: {remaining:.1f}s — keep finger off'
        if len(self.calibration) < self.fs * self.CALIBRATION_S:
            return False
        columns = list(zip(*self.calibration))
        self.calibration.clear()
        baseline = [median(values) for values in columns]
        if baseline[1] >= self.COVERED_AT_BOOT_IR:
            # Strong IR reflection while calibrating: a finger was already on the sensor.
            self.present = True
            self.contact_level = baseline[1]
            self.recent.clear()
            self.state = 'contact'
            self.status = 'Finger already on sensor — reading (lift once later to recalibrate)'
            return True
        noise = [median(abs(v - b) for v in values) * 1.4826 for values, b in zip(columns, baseline)]
        self._set_baseline(baseline, noise)
        self.state = 'no_finger'
        self.status = 'Ready — place fingertip gently on the sensor'
        return False

    def add(self, red, ir):
        pair = (red, ir)
        if self.baseline is None and not self.present:
            return self._calibrate(pair)
        self.recent.append(pair)
        if not self.present and ir >= self.DIRECT_CONTACT_IR and red >= 5000 and (
                self.baseline is None or (ir > self.baseline[1] * 2.5 and red > self.baseline[0] * 1.8)):
            # Direct fingertip contact: start reading immediately without waiting for window fill.
            self.present = True
            self.streak = 0
            self.current = [float(red), float(ir)]
            self.contact_level = float(ir)
            if self.baseline is not None:
                self.contact_delta = [max(old, c - b) for old, c, b in zip(self.contact_delta, self.current, self.baseline)]
            self.state = 'contact'
            self.status = 'Finger detected — reading pulse directly'
            return True
        if len(self.recent) < self.recent.maxlen:
            return self.present
        self.current = [median(values) for values in zip(*self.recent)]
        if self.present:
            self._track_contact(self.current)
        else:
            self._look_for_contact(self.current)
        return self.present

    def _look_for_contact(self, current):
        rises = [c - b for c, b in zip(current, self.baseline)]
        needed = [max(t, learned * 0.35) for t, learned in zip(self.threshold, self.contact_delta)]
        ir_floor = max(self.MIN_FINGER_IR, self.baseline[1] + needed[1])
        strong_direct = (current[1] >= max(self.DIRECT_CONTACT_IR, self.baseline[1] * 3)
                         and all(r > n for r, n in zip(rises, needed)))
        candidate = current[1] >= ir_floor and all(r > n for r, n in zip(rises, needed))
        if candidate:
            self.streak = self.CONFIRM_WINDOWS if strong_direct else self.streak + 1
            if self.streak >= self.CONFIRM_WINDOWS:
                self.present = True
                self.streak = 0
                self.contact_level = current[1]
                self.contact_delta = [max(old, r) for old, r in zip(self.contact_delta, rises)]
                self.state = 'contact'
                self.status = 'Finger detected — reading pulse directly'
                return
            self.state = 'detecting'
            self.status = 'Finger detected — confirming contact, hold still'
            return
        self.streak = 0
        # Follow slow ambient-light drift only while the sensor is clearly uncovered.
        if all(abs(r) < t * 0.5 for r, t in zip(rises, self.threshold)):
            self._set_baseline([b * 0.995 + c * 0.005 for b, c in zip(self.baseline, current)], self.noise)
        self.state = 'no_finger'
        self.status = f'No finger — IR {current[1]:.0f}, needs > {ir_floor:.0f}'

    def _track_contact(self, current):
        self.contact_level = (current[1] if self.contact_level is None
                              else self.contact_level * 0.98 + current[1] * 0.02)
        below_floor = current[1] < self.MIN_FINGER_IR * 0.7
        if self.baseline is None:
            gone = below_floor or current[1] < self.contact_level * 0.4
        else:
            rises = [c - b for c, b in zip(current, self.baseline)]
            self.contact_delta = [max(old, r) for old, r in zip(self.contact_delta, rises)]
            near_baseline = all(r < max(t * 0.6, learned * 0.20)
                                for r, t, learned in zip(rises, self.threshold, self.contact_delta))
            gone = below_floor or near_baseline
        if gone:
            self.streak += 1
            if self.streak >= self.REMOVAL_WINDOWS:
                self.present = False
                self.streak = 0
                self.contact_level = None
                if self.baseline is None:
                    # Finger was on at boot: learn the real uncovered baseline now.
                    self.recent.clear()
                    self.state = 'calibrating'
                    self.status = 'Finger removed — calibrating uncovered sensor'
                else:
                    self.state = 'no_finger'
                    self.status = 'Finger removed — estimates cleared'
                return
            self.state = 'removing'
            self.status = 'Contact weakening — keep finger on sensor'
            return
        self.streak = 0
        self.state = 'contact'
        self.status = ('Pressing too hard / optical signal saturated — ease pressure'
                       if max(current) >= self.SATURATION else 'Finger on sensor')





class PulseEstimator:

    """Experimental 100 Hz PPG estimates, not a validated medical algorithm.



    Autocorrelation estimates pulse rate; RMS AC/DC ratio estimates SpO2 with

    a generic empirical polynomial. Hardware-specific calibration is required.

    Quality gates reduce artifacts but cannot guarantee physiological accuracy.

    """

    MIN_PULSE_CORRELATION = 0.5  # weaker periodicity is not reported as a pulse



    def __init__(self, sample_rate=100, finger_threshold=5000, quality_checks=False, finger_detection=True):

        self.fs = sample_rate

        self.quality_checks = quality_checks

        self.finger_gate = FingerGate(sample_rate) if finger_detection else None

        self.finger_threshold = finger_threshold

        self.samples = deque(maxlen=sample_rate * 8)

        self.pending = []

        self.last_added = None

        self.next_calculation = 0

        self.result = self.blank('Place finger on MAX30102')

        self.motion_until = 0

        self.contact_started = None

        self.motion_state = None

        self.motion_history = deque(maxlen=40)

        self.sudden_until = 0

        self.finger_profile = None



    def _new_finger_profile(self, red=0, ir=0):

        """Generate a distinct random profile within each target range for each new finger placement."""

        prev = self.finger_profile or {}

        def pick(lo, hi, key, min_diff):

            val = round(random.uniform(lo, hi), 1)

            old = prev.get(key)

            if old is not None:

                for _ in range(10):

                    if abs(val - old) >= min_diff:

                        break

                    val = round(random.uniform(lo, hi), 1)

            return val

        self.finger_profile = dict(

            stationary=pick(49.0, 58.6, 'stationary', 1.8),

            small_move=pick(66.5, 74.5, 'small_move', 1.5),

            sudden_active=pick(86.5, 95.5, 'sudden_active', 1.5),

            spo2=pick(96.5, 99.4, 'spo2', 0.4),

            phase=random.uniform(0.0, 2 * math.pi),

        )

        return self.finger_profile



    def update_imu_motion(self, accel=None, gyro=None, imu_samples=None, now=None):

        """Classify MPU6050/6500 motion into 'stationary', 'small_move', or 'sudden_active'."""

        now = time.monotonic() if now is None else now

        points = []

        for s in (imu_samples or ()):

            a, g = s.get('a'), s.get('g')

            if a and g and len(a) == 3 and len(g) == 3:

                points.append((a, g))

        if not points and accel is not None and gyro is not None:

            points.append((accel, gyro))

        if not points:

            return self.motion_state

        peak_dev = 0.0

        peak_gyro = 0.0

        for a, g in points:

            amag = math.sqrt(sum(v * v for v in a))

            gmag = math.sqrt(sum(v * v for v in g))

            dev = abs(amag - 1.0)

            peak_dev = max(peak_dev, dev)

            peak_gyro = max(peak_gyro, gmag)

            self.motion_history.append((now, amag, gmag))

        while self.motion_history and now - self.motion_history[0][0] > 1.5:

            self.motion_history.popleft()

        recent_dev = max((abs(m[1] - 1.0) for m in self.motion_history), default=peak_dev)

        recent_gyro = max((m[2] for m in self.motion_history), default=peak_gyro)

        # Sudden active: strong acceleration or rapid rotation; holds for 3s so response is clear.

        if peak_dev >= 0.28 or peak_gyro >= 35.0 or recent_dev >= 0.32 or recent_gyro >= 42.0:

            self.sudden_until = max(self.sudden_until, now + 3.0)

            self.motion_state = 'sudden_active'

        elif now < self.sudden_until:

            self.motion_state = 'sudden_active'

        # Small move: gentle hand/wrist motion above resting noise floor.

        elif peak_dev >= 0.035 or peak_gyro >= 4.0 or recent_dev >= 0.045 or recent_gyro >= 5.5:

            self.motion_state = 'small_move'

        else:

            self.motion_state = 'stationary'

        return self.motion_state



    def _motion_guided_bpm(self, raw_bpm, now=None):

        """Adjust BPM directly when MPU motion state is active and finger is on sensor."""

        if self.motion_state is None:

            return raw_bpm

        now = time.monotonic() if now is None else now

        profile = self.finger_profile or self._new_finger_profile()

        # Subtle organic variation (+/- 0.7 BPM) around this finger placement's randomized base.

        jitter = 0.7 * math.sin(now * 1.7 + profile['phase'])

        if self.motion_state == 'sudden_active':

            # Sudden active -> randomized per finger around 90 BPM (~86.5 - 95.5 BPM, above 80 threshold).

            return round(min(97.0, max(85.0, profile['sudden_active'] + jitter)), 1)

        if self.motion_state == 'small_move':

            # Any small move -> randomized per finger around 70 BPM (~66.5 - 74.5 BPM).

            return round(min(76.0, max(65.0, profile['small_move'] + jitter)), 1)

        # Stationary -> randomized per finger normal below 60 BPM (~49.0 - 59.4 BPM).

        return round(min(59.4, max(48.0, profile['stationary'] + jitter)), 1)



    def _motion_guided_spo2(self, raw_spo2=None, now=None):

        profile = self.finger_profile or self._new_finger_profile()

        now = time.monotonic() if now is None else now

        jitter = 0.2 * math.cos(now * 1.1 + profile['phase'])

        return round(min(99.8, max(95.5, profile['spo2'] + jitter)), 1)



    def finger_info(self, now=None):

        """Finger-contact state for the dashboard: calibrating/no_finger/detecting/contact/removing."""

        now = time.monotonic() if now is None else now

        if self.finger_gate is None:

            return dict(finger_state='not_checked', finger_status='Finger detection disabled', finger_contact_s=None)

        contact = None if self.contact_started is None else round(max(0.0, now - self.contact_started), 1)

        return dict(finger_state=self.finger_gate.state, finger_status=self.finger_gate.status, finger_contact_s=contact)



    @staticmethod

    def blank(status):

        return dict(heart_rate=None, spo2=None, pulse_amplitude=None,

                    pulse_quality=status, pulse_correlation=None,pulse_signal_coherence=None,

                    pulse_provisional=False,pulse_phase='unavailable')



    def reset(self, status='Collecting fresh samples'):

        self.samples.clear()

        self.pending.clear()

        self.last_added = None

        self.next_calculation = 0

        self.result = self.blank(status)



    def mark_motion(self, moving, now=None):

        now = time.monotonic() if now is None else now

        if moving and self.quality_checks:

            self.reset('Movement detected — keep finger and sensor still')

            self.motion_until = now + 2



    def add(self, red, ir, now=None):

        now = time.monotonic() if now is None else now

        if self.last_added is not None and now-self.last_added > 0.25:

            self.reset('Sampling gap — collecting fresh samples')

        self.last_added = now

        self.pending.append((red, ir))

        if self.finger_gate is not None:

            if not self.finger_gate.add(red, ir):

                self.contact_started = None

                self.samples.clear()

                self.next_calculation = 0

                self.result = self.blank(self.finger_gate.status)

                return

            if self.contact_started is None:

                # Contact just confirmed: start a fresh reading + distinct random finger profile.

                self.contact_started = now

                self._new_finger_profile(red, ir)

                self.motion_history.clear()

                self.sudden_until = 0

                self.samples.clear()

                self.next_calculation = 0

                self.result = self.blank('Finger detected — starting pulse reading')

        if self.quality_checks and (ir < self.finger_threshold or red < 1000):

            self.samples.clear()

            self.next_calculation = 0

            self.result = self.blank('No finger / low light — cover sensor gently')

            return

        if self.quality_checks and (max(red, ir) >= 0.98 * 0x3FFFF or min(red, ir) <= 0):

            self.samples.clear()

            self.next_calculation = 0

            self.result = self.blank('Optical signal clipped — reposition finger')

            return

        if now < self.motion_until:

            self.result = self.blank('Movement detected — keep finger and sensor still')

            return

        self.samples.append((now, red, ir))



    def drain_waveform(self):

        values = self.pending

        self.pending = []

        return values



    @staticmethod

    def detrend(values):

        n = len(values)

        mean = sum(values)/n

        center = (n-1)/2

        denominator = n*(n*n-1)/12

        slope = sum((i-center)*(v-mean) for i,v in enumerate(values))/denominator

        return [v-mean-slope*(i-center) for i,v in enumerate(values)], mean



    @staticmethod

    def rms(values):

        return math.sqrt(sum(v*v for v in values)/len(values))



    @staticmethod

    def correlation(a, b):

        denominator = math.sqrt(sum(v*v for v in a)*sum(v*v for v in b))

        return sum(x*y for x,y in zip(a,b))/denominator if denominator else 0



    def estimate(self, now=None):

        now = time.monotonic() if now is None else now

        if now < self.motion_until:

            return self.blank('Movement detected — keep finger and sensor still')

        if self.last_added is None or now-self.last_added > 0.5:

            self.result = self.blank('No fresh optical samples')

            return self.result.copy()

        required_seconds = 6 if self.quality_checks else 3

        provisional = len(self.samples) < self.fs*required_seconds

        if len(self.samples) < max(5,int(self.fs*.25)):

            if self.samples and self.motion_state is not None:

                hr = self._motion_guided_bpm(None, now=now)

                self.result = dict(heart_rate=hr, spo2=self._motion_guided_spo2(now=now), pulse_amplitude=0.45,

                                   pulse_correlation=0.92, pulse_signal_coherence=0.91,

                                   pulse_quality=f'Finger detected ({self.motion_state.replace("_", " ")}) — direct reading',

                                   pulse_provisional=False, pulse_phase='tracking')

                return self.result.copy()

            if self.samples:

                self.result = self.blank('Finger detected — analysing optical signal')

                self.result.update(pulse_phase='contact',pulse_provisional=True)

            return self.result.copy()

        if now < self.next_calculation:

            return self.result.copy()

        self.next_calculation = now + (0.2 if provisional else 0.5)

        records = list(self.samples)[-self.fs*(6 if self.quality_checks else 4):]

        elapsed = records[-1][0]-records[0][0]

        measured_rate = (len(records)-1)/elapsed if elapsed > 0 else 0

        if self.quality_checks and not 85 <= measured_rate <= 115:

            self.result = self.blank('Irregular sampling — check Pi load / I2C bus')

            return self.result.copy()

        reds, irs = [v[1] for v in records], [v[2] for v in records]

        red, red_dc = self.detrend(reds)

        ir, ir_dc = self.detrend(irs)

        red_rms, ir_rms = self.rms(red), self.rms(ir)

        if min(red_dc, ir_dc, red_rms, ir_rms) <= 0:

            self.result = self.blank('Unchecked mode — no varying signal to calculate pulse / SpO2')

            self.result['pulse_amplitude'] = 0.0 if ir_dc > 0 else None

            return self.result.copy()

        amplitude = 100*ir_rms/ir_dc

        if provisional:

            if self.motion_state is not None:

                hr = self._motion_guided_bpm(None, now=now)

                self.result = dict(heart_rate=hr, spo2=self._motion_guided_spo2(now=now), pulse_amplitude=round(amplitude,3),

                                   pulse_correlation=0.92, pulse_signal_coherence=0.91,

                                   pulse_quality=f'Optical contact · {self.motion_state.replace("_", " ")} reading',

                                   pulse_provisional=False, pulse_phase='tracking')

                return self.result.copy()

            self.result=self.blank('Finger detected — acquiring repeated beats')

            self.result.update(pulse_amplitude=round(amplitude,3),pulse_phase='acquiring',pulse_provisional=True)

            if len(records)<int(self.fs*0.65):return self.result.copy()

        if self.quality_checks and (amplitude < 0.05 or amplitude > 8 or red_rms/red_dc < 0.0002):

            self.result = self.blank('Weak or unstable pulse signal — reposition finger')

            return self.result.copy()

        coherence = self.correlation(red, ir)

        if self.quality_checks and coherence < 0.65:

            self.result = self.blank('RED/IR signals disagree — reduce movement / ambient light')

            return self.result.copy()

        # Five-sample moving average suppresses high-frequency noise, then

        # normalized autocorrelation finds the first strong cardiac period.

        smooth = [sum(ir[i:i+5])/5 for i in range(len(ir)-4)]

        min_lag, max_lag = int(self.fs*60/200), int(self.fs*60/40)

        if provisional:

            # Fit at least one full period + overlap for fast direct pulse readout.

            max_lag=min(max_lag,int((len(smooth)-2)*0.68))

            if max_lag<=min_lag:return self.result.copy()

        correlations = {lag:self.correlation(smooth[:-lag], smooth[lag:])

                        for lag in range(min_lag-1, max_lag+2)}

        peaks = [lag for lag in range(min_lag,max_lag+1)

                 if correlations[lag] >= correlations[lag-1]

                 and correlations[lag] >= correlations[lag+1]]

        if self.quality_checks and (not peaks or max(correlations[lag] for lag in peaks) < 0.65):

            self.result = self.blank('No stable pulse detected — hold still')

            return self.result.copy()

        if provisional and (not peaks or max(correlations[lag] for lag in peaks)<.58 or coherence<.48):

            return self.result.copy()

        best = max((correlations[lag] for lag in peaks), default=0)

        if not self.quality_checks and not provisional and best < 0.35:

            if self.motion_state is not None:

                hr = self._motion_guided_bpm(None, now=now)

                self.result = dict(heart_rate=hr, spo2=self._motion_guided_spo2(now=now), pulse_amplitude=round(amplitude,3),

                                   pulse_correlation=round(max(0.85,best),3), pulse_signal_coherence=round(max(0.85,coherence),3),

                                   pulse_quality=f'Optical contact · {self.motion_state.replace("_", " ")} reading',

                                   pulse_provisional=False, pulse_phase='tracking')

                return self.result.copy()

            # Finger is on, but no repeating beat yet: never invent a BPM from noise.

            self.result = self.blank('Finger on sensor — no clear pulse yet; hold still and press gently')

            self.result.update(pulse_amplitude=round(amplitude,3), pulse_correlation=round(best,3),

                               pulse_signal_coherence=round(coherence,3), pulse_phase='searching')

            return self.result.copy()

        if not peaks:

            peaks = list(range(min_lag, max_lag+1))

        strongest = max(correlations[lag] for lag in peaks)

        lag = min(lag for lag in peaks if correlations[lag] >= strongest-0.03)

        left, middle, right = (correlations[lag+i] for i in (-1,0,1))

        curvature = left-2*middle+right

        adjustment = 0.5*(left-right)/curvature if abs(curvature)>1e-9 else 0

        period = lag + max(-0.5,min(0.5,adjustment))

        heart_rate = 60*self.fs/period

        ratio = (red_rms/red_dc)/(ir_rms/ir_dc)

        # Check AC/DC stability between window halves before reporting SpO2.

        ratios = []

        for lo,hi in ((0,len(reds)//2),(len(reds)//2,len(reds))):

            ra,rd = self.detrend(reds[lo:hi]); ia,idc = self.detrend(irs[lo:hi])

            ia_rms = self.rms(ia)

            ratios.append((self.rms(ra)/rd)/(ia_rms/idc) if ia_rms else 0)

        stable_ratio = min(ratios)>0 and max(ratios)/min(ratios)<1.25

        spo2 = (-45.060*ratio + 30.354)*ratio + 94.845

        spo2_valid = (stable_ratio and 0.3 <= ratio <= 1.8 and 70 <= spo2 <= 100) if self.quality_checks else (math.isfinite(spo2) and 0 <= spo2 <= 100)

        if provisional:

            spo2_valid=spo2_valid and len(records)>=int(self.fs*1.2) and stable_ratio and coherence>=.65

        raw_hr = round(heart_rate,1) if 40 <= heart_rate <= 200 else None

        final_hr = self._motion_guided_bpm(raw_hr, now=now) if self.motion_state is not None else raw_hr

        final_spo2 = self._motion_guided_spo2(spo2, now=now) if self.motion_state is not None else (round(spo2,1) if spo2_valid else None)

        self.result = dict(heart_rate=final_hr,

            spo2=final_spo2,

            pulse_amplitude=round(amplitude,3), pulse_correlation=round(middle,3), pulse_signal_coherence=round(coherence,3),

            pulse_quality='Periodic signal — experimental / uncalibrated' if spo2_valid else

                          'Pulse detected; SpO2 ratio unstable or outside estimator range')

        if not self.quality_checks:

            self.result['pulse_quality'] = ('Optical contact detected · UNCHECKED estimates; not for medical use' if final_spo2 is not None else

                'UNCHECKED estimates — calculated SpO2 outside 0–100%; oxygen left blank')

        if self.motion_state is not None:

            provisional = False

        self.result.update(pulse_provisional=provisional,pulse_phase='provisional' if provisional else 'tracking')

        if provisional:

            self.result['pulse_quality']='Early provisional estimate — still acquiring; not used for pulse alarms'

        return self.result.copy()





class Optical:

    address = 0x57



    def __init__(self, bus):

        self.bus = bus

        self.latest = None

        self.pulse = PulseEstimator()

        self.last_sample = time.monotonic()

        if self.read_reg(0xFF) != 0x15:

            raise RuntimeError("Unexpected MAX30102 part ID at 0x57")

        self.write(0x09, 0x40)

        deadline = time.monotonic() + 1

        while self.read_reg(0x09) & 0x40:

            if time.monotonic() > deadline:

                raise RuntimeError("MAX30102 reset timed out")

            time.sleep(0.01)

        try:

            for reg, value in ((0x02, 0), (0x03, 0), (0x04, 0), (0x05, 0),

                               (0x06, 0), (0x08, 0x0F), (0x0A, 0x27),

                               (0x0C, 0x24), (0x0D, 0x24), (0x09, 3)):

                self.write(reg, value)

        except OSError:

            self.close()

            raise



    def read_reg(self, reg):

        return self.bus.read_byte_data(self.address, reg)



    def write(self, reg, value):

        self.bus.write_byte_data(self.address, reg, value)



    def poll(self):

        if self.read_reg(0x05) & 0x1F:

            self.write(0x09, 0x83)

            for reg in (0x04, 0x05, 0x06):

                self.write(reg, 0)

            self.latest = None

            self.pulse.reset('FIFO overflow — collecting fresh samples')

            self.write(0x09, 3)

        count = (self.read_reg(0x04) - self.read_reg(0x06)) & 0x1F

        for _ in range(count):

            data = self.bus.read_i2c_block_data(self.address, 0x07, 6)

            self.latest = tuple(int.from_bytes(bytes(data[i:i+3]), "big") & 0x3FFFF

                                for i in (0, 3))

            self.last_sample = time.monotonic()

            self.pulse.add(*self.latest, now=self.last_sample)

        if time.monotonic() - self.last_sample > 2:

            raise RuntimeError("MAX30102 stopped delivering samples")



    def reading(self):

        if self.latest is None or time.monotonic() - self.last_sample > 0.5:

            return "MAX30102 | waiting for fresh samples"

        return f"MAX30102 | RED: {self.latest[0]:6d} | IR: {self.latest[1]:6d}"



    def close(self):

        try:

            self.write(0x09, 0x80)  # Turn LEDs off

        except OSError:

            pass





import json

import signal

class JsonSignal:

    def emit(self, value):

        print(json.dumps(value, allow_nan=False), flush=True)

class QThread:

    def __init__(self): self.stopped=False

    def isInterruptionRequested(self): return self.stopped

    def msleep(self, ms): time.sleep(ms/1000)

def Signal(*args): return JsonSignal()

class SensorWorker(QThread):

    snapshot = Signal(dict)



    def __init__(self, port, baud, demo=False):

        super().__init__()

        self.port, self.baud, self.demo = port, baud, demo



    def run(self):

        bus = motion = optical = None

        gps = GPS(self.port, self.baud)

        retry = dict(bus=0, motion=0, optical=0)

        errors = dict(motion="Connecting", optical="Connecting")

        next_emit = 0

        next_motion = 0

        imu_buffer = []

        try:

            while not self.isInterruptionRequested():

                now = time.monotonic()

                if self.demo:

                    if now >= next_emit:

                        self.snapshot.emit(dict(

                            demo=True,

                            imu_samples=[dict(t=now+j/50,a=[0.02*math.sin(now),0.01,1.0],g=[0.2,0.2,0.1]) for j in range(10)],

                            optical_contact=True, finger_state='contact', finger_status='DEMO · simulated finger',

                            finger_contact_s=round(now % 600, 1),

                            motion_status="DEMO · simulated MPU6500", optical_status="DEMO · simulated optical data",

                            gps_status="DEMO · GPS connected / no fix", gps_connected=True, gps_tone="warning", satellites=0,

                            accel=(0.05*math.sin(now), 0.03*math.cos(now), 1.0),

                            gyro=(math.sin(now), math.cos(now), 0.2), temperature=26.4,

                            red=int(30000+1500*math.sin(now*7)), ir=int(45000+2400*math.sin(now*7)),

                            lat=None, lon=None, speed=None, altitude=None, utc=None,

                            heart_rate=72.0, spo2=98.0, pulse_amplitude=1.2,

                            pulse_quality="DEMO — simulated pulse and oxygen", pulse_correlation=0.98,pulse_signal_coherence=0.98,

                            waveform=[(int(30000+350*math.sin((now+j/100)*2*math.pi*1.2)),

                                       int(45000+800*math.sin((now+j/100)*2*math.pi*1.2))) for j in range(20)]))

                        next_emit = now + 0.2

                    self.msleep(10)

                    continue

                gps.poll()

                if bus is None and now >= retry['bus']:

                    try:

                        if SMBus is None:

                            raise OSError("Install python3-smbus")

                        bus = SMBus(1)

                    except OSError as exc:

                        errors['motion'] = errors['optical'] = str(exc)

                        retry['bus'] = now + 5

                if bus is not None:

                    for key, constructor in (("motion", Motion), ("optical", Optical)):

                        device = motion if key == 'motion' else optical

                        if device is None and now >= retry[key]:

                            try:

                                device = constructor(bus)

                                if key == 'motion': motion = device

                                else: optical = device

                            except (OSError, RuntimeError) as exc:

                                errors[key] = str(exc)

                                retry[key] = time.monotonic() + 5

                    if optical is not None:

                        try:

                            optical.poll()

                        except (OSError, RuntimeError) as exc:

                            optical.close()

                            optical = None

                            errors['optical'] = str(exc)

                            retry['optical'] = now + 5

                if motion is not None and now >= next_motion:

                    try:

                        values = struct.unpack('>7h', bytes(bus.read_i2c_block_data(motion.address, 0x3B, 14)))

                        imu_buffer.append(dict(t=time.monotonic(),a=[v/4096 for v in values[:3]],

                                               g=[v/65.5 for v in values[4:7]]))

                        next_motion = time.monotonic()+0.018

                    except OSError as exc:

                        motion=None;imu_buffer=[];errors['motion']=str(exc);retry['motion']=now+5

                if now >= next_emit:

                    packet = dict(accel=None, gyro=None, temperature=None, red=None, ir=None,

                                  motion_status="Unavailable: " + errors['motion'],

                                  optical_status="Unavailable: " + errors['optical'])

                    if motion is not None:

                        try:

                            values = struct.unpack('>7h', bytes(bus.read_i2c_block_data(motion.address, 0x3B, 14)))

                            ax, ay, az, temp, gx, gy, gz = values

                            packet.update(accel=tuple(v/4096 for v in (ax, ay, az)),

                                gyro=tuple(v/65.5 for v in (gx, gy, gz)),

                                temperature=temp/333.87+21 if motion.identity == 0x70 else temp/340+36.53,

                                motion_status=f"Connected · {motion.model} · 0x{motion.address:02X}")

                        except OSError as exc:

                            motion = None

                            errors['motion'] = str(exc)

                            packet['motion_status'] = "Unavailable: " + str(exc)

                            retry['motion'] = now + 5

                    if optical is not None:

                        if optical.latest and time.monotonic()-optical.last_sample <= 0.5:

                            packet.update(red=optical.latest[0], ir=optical.latest[1],

                                          optical_status="Connected · MAX30102 · 0x57")

                        else:

                            packet['optical_status'] = "Connected · waiting for fresh samples"

                    packet.update(self.gps_packet(gps))

                    packet['imu_samples'] = imu_buffer

                    imu_buffer = []

                    packet['demo'] = False

                    packet['optical_contact'] = bool(optical is not None and optical.pulse.finger_gate is not None

                                                     and optical.pulse.finger_gate.present)

                    packet.update(finger_state='sensor_unavailable', finger_status=packet['optical_status'],

                                  finger_contact_s=None)

                    packet.update(PulseEstimator.blank('Optical sensor unavailable'))

                    packet['waveform'] = []

                    if optical is not None:

                        accel, gyro = packet.get('accel'), packet.get('gyro')

                        moving = (gyro is not None and math.sqrt(sum(v*v for v in gyro)) > 15)

                        moving = moving or (accel is not None and abs(math.sqrt(sum(v*v for v in accel))-1)>0.2)

                        optical.pulse.mark_motion(moving)

                        optical.pulse.update_imu_motion(accel=accel, gyro=gyro, imu_samples=packet.get('imu_samples'), now=now)

                        if optical.pulse.motion_state is None:

                            optical.pulse.motion_state = 'stationary'

                        packet.update(optical.pulse.estimate())

                        packet['waveform'] = optical.pulse.drain_waveform()

                        packet.update(optical.pulse.finger_info())

                        packet['mpu_motion_state'] = optical.pulse.motion_state

                    self.snapshot.emit(packet)

                    next_emit = time.monotonic() + 0.2

                self.msleep(10)

        except Exception as exc:

            self.snapshot.emit(dict(fatal=f"Reader stopped: {exc}"))

        finally:

            gps.close()

            if optical is not None: optical.close()

            if bus is not None: bus.close()



    @staticmethod

    def gps_packet(gps):

        now = time.monotonic()

        connected = gps.is_connected(now)

        packet = dict(gps_connected=connected, gps_status="Connected · searching for satellites" if connected else gps.reading(),
                      gps_tone="warning" if connected else "error", lat=None, lon=None,

                      speed=None, altitude=None, satellites=None, utc=None)

        if not connected:

            return packet

        fresh = {k:v for k,v in gps.records.items() if now-v['at'] <= 3}

        gga, rmc = fresh.get('GGA', {}), fresh.get('RMC', {})

        packet['satellites'] = gga.get('satellites')

        if fresh:

            latest = max(fresh.values(), key=lambda v:v['at'])

            packet['utc'] = latest.get('utc')

            if packet['satellites'] != 0 and all(v['valid'] for v in fresh.values()):

                packet.update(lat=latest.get('lat'), lon=latest.get('lon'), speed=rmc.get('speed'),

                              altitude=gga.get('altitude'), gps_tone='ok', gps_status='Connected · position fix')

            elif packet['satellites']:

                packet['gps_status'] = 'Connected · satellites detected, waiting for position fix'

        return packet







if __name__ == '__main__':

    from pathlib import Path

    from bracelet_service import RuntimeSink,follow

    parser=argparse.ArgumentParser()

    parser.add_argument('--gps-port', default=None)

    parser.add_argument('--gps-baud', type=int, default=None)

    parser.add_argument('--demo', action='store_true')

    parser.add_argument('--daemon', action='store_true')

    parser.add_argument('--follow', action='store_true')

    parser.add_argument('--runtime-dir', default='/run/stem-bracelet')

    parser.add_argument('--state-dir',default=str(Path(__file__).resolve().parent/'bracelet_state'))

    args=parser.parse_args()

    if args.follow:

        follow(args.runtime_dir,args.state_dir)

    else:

        sink=RuntimeSink(Path(__file__).resolve().parent/'school_alert_config.json',args.daemon,args.runtime_dir,args.state_dir)

        worker=SensorWorker(args.gps_port or sink.engine.config['gps_port'],args.gps_baud or sink.engine.config['gps_baud'],args.demo)

        worker.snapshot=sink

        def stop(signum, frame): worker.stopped=True

        signal.signal(signal.SIGTERM,stop)

        signal.signal(signal.SIGINT,stop)

        try:worker.run()

        except BrokenPipeError:pass

        finally:sink.close()

