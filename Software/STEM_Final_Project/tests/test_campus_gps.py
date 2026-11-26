import sys,tempfile,unittest,math
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sensor_stream import GPS,SensorWorker
from website_monitor import Monitor,DEFAULTS,validate
class Tests(unittest.TestCase):
 def test_uart_silence_search_fix_and_disconnect(self):
  gps=GPS()
  gps.connection=object()
  def feed(body):
   checksum=0
   for char in body:checksum^=ord(char)
   gps.parse(f'${body}*{checksum:02X}'.encode())
  with patch('sensor_stream.time.monotonic',return_value=2) as clock:
   self.assertFalse(SensorWorker.gps_packet(gps)['gps_connected'])
   gps.parse(b'$GPGGA,123519,,,,,0,00,,,,,,,*FF')
   self.assertFalse(SensorWorker.gps_packet(gps)['gps_connected'])
   feed('GPGGA,123519,,,,,0,00,,,,,,,')
   packet=SensorWorker.gps_packet(gps)
   self.assertTrue(packet['gps_connected']);self.assertEqual(packet['satellites'],0)
   self.assertIn('searching',packet['gps_status']);self.assertIsNone(packet['lat'])
   feed('GPGGA,123519,3000.000,N,03100.000,E,1,08,1.0,0.0,M,0.0,M,,')
   packet=SensorWorker.gps_packet(gps)
   self.assertEqual((packet['lat'],packet['lon'],packet['satellites']),(30,31,8))
   clock.return_value=8
   packet=SensorWorker.gps_packet(gps)
   self.assertFalse(packet['gps_connected']);self.assertIsNone(packet['satellites'])
   feed('GPGGA,123526,,,,,0,00,,,,,,,')
   self.assertTrue(SensorWorker.gps_packet(gps)['gps_connected'])
 def test_zero_satellite_timer_and_wifi(self):
  with tempfile.TemporaryDirectory() as tmp:
   m=Monitor(tmp,start_thread=False);m.settings=dict(DEFAULTS,wifi_enabled=True,wifi_ssid='School')
   p=dict(satellites=0,gps_tone='warning',gps_status='Connected / no fix',wifi=dict(known=True,connected=True,ssid='School',age_seconds=0))
   try:
    self.assertEqual(m.update(p,0)[2]['gps_state'],'searching')
    for t in range(1,45):
     result=m.update(p,t);self.assertFalse(any(e['kind']=='website_gps_loss' and e['state']=='active' for e in result[0]))
    events,_,status,_=m.update(p,45);self.assertEqual(status['gps_state'],'signal_lost');self.assertEqual(status['presence'],'in_school');self.assertTrue(any(e['kind']=='website_gps_loss' for e in events))
    p.update(satellites=5);self.assertEqual(m.update(p,46)[2]['gps_state'],'no_fix')
   finally:m.close()
 def test_50m_square_valid_fix_required(self):
  with tempfile.TemporaryDirectory() as tmp:
   m=Monitor(tmp,start_thread=False);m.settings=dict(DEFAULTS,boundary_enabled=True,lat=30,lon=31)
   try:
    p=dict(satellites=8,gps_tone='warning',gps_status='Connected',lat=30,lon=31)
    self.assertEqual(m.update(p,0)[2]['presence'],'unknown')
    p['gps_tone']='ok';self.assertEqual(m.update(p,1)[2]['distance_m'],0)
    p['lat']=30+26/(6371000*math.pi/180);self.assertGreater(m.update(p,2)[2]['distance_m'],25);self.assertEqual(p['satellites'],8)
   finally:m.close()
 def test_timer_limits(self):
  for x in (29,61):
   with self.assertRaises(ValueError):validate(dict(DEFAULTS,gps_loss_s=x))
if __name__=='__main__':unittest.main()
