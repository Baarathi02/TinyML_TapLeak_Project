import streamlit as st
import serial, serial.tools.list_ports
import sounddevice as sd
import numpy as np
import time, threading, re, io, wave, csv, subprocess, tempfile, queue
from pathlib import Path
from scipy.signal import resample_poly
from math import gcd
from audio_features import extract_features, SR, WINDOW
from alerts import notify

class Session:
    def __init__(self):
        self.stop=threading.Event(); self.lock=threading.Lock(); self.logs=[]; self.rows=[]; self.audio=[]; self.latest={}; self.alert=False; self.results=[]; self.error=''; self.done=False
    def receive(self,ser):
        while ser.in_waiting:
            line=ser.readline().decode(errors='replace').strip()
            if not line: continue
            with self.lock:
                self.logs.append(f'{time.monotonic()-self.start:.3f} {line}')
                m=re.match(r'MOISTURE:(\d+) WET:(\d+)',line)
                if m: self.latest.update(adc=int(m[1]),wet=int(m[2]))
                m=re.match(r'RAW:(\d+) CONF:([\d.]+)',line)
                if m: self.latest.update(raw=int(m[1]))
                m=re.match(r'CLASS:(\d+) CONF:([\d.]+) WET:(\d+) DRIPS:(\d+)',line)
                if m:
                    self.latest.update(cls=int(m[1]),confidence=float(m[2]),wet=int(m[3]),drips=int(m[4])); self.rows.append(dict(seconds=round(time.monotonic()-self.start,3),**self.latest))
                if line.startswith('DRIP_COUNT:'): self.latest['drips']=int(line.split(':')[1])
                if line=='LEAK_DETECTED' and not self.alert:
                    self.alert=True; threading.Thread(target=self.send_alert,daemon=True).start()
    def send_alert(self):
        result=notify()
        with self.lock: self.results.extend(result)
    def run(self,port,device,rate,gain,uploaded):
        self.start=time.monotonic()
        try:
            extract_features(np.zeros(WINDOW,dtype=np.float32))
            with serial.Serial(port,115200,timeout=.05,write_timeout=2) as ser:
                time.sleep(2); ser.write(b'RESET\n'); self.receive(ser)
                def process(x):
                    x=np.asarray(x,dtype=np.float32); v=extract_features(np.clip(x*gain,-1,1)); self.latest['rms_dbfs']=round(20*np.log10(max(1e-8,np.sqrt(np.mean(x*x)))),1)
                    ser.write(('F,'+','.join(f'{z:.9g}' for z in v)+'\n').encode()); self.receive(ser)
                if uploaded is not None:
                    name,data=uploaded
                    with tempfile.TemporaryDirectory() as d:
                        p=Path(d)/('audio'+Path(name).suffix); p.write_bytes(data)
                        r=subprocess.run(['ffmpeg','-v','error','-i',str(p),'-vn','-ac','1','-ar',str(SR),'-f','s16le','pipe:1'],capture_output=True,check=True)
                    y=np.frombuffer(r.stdout,dtype='<i2').astype(np.float32)/32768
                    for i in range(0,len(y),WINDOW):
                        if self.stop.is_set(): break
                        x=y[i:i+WINDOW]; self.audio.append(x.copy()); process(x); self.stop.wait(len(x)/SR)
                else:
                    q=queue.Queue(); block=int(rate/4); g=gcd(rate,SR)
                    def callback(indata,frames,t,status):
                        if status: self.logs.append('Microphone: '+str(status))
                        q.put(indata[:,0].copy())
                    with sd.InputStream(device=device,samplerate=rate,channels=1,dtype='float32',blocksize=block,callback=callback):
                        while not self.stop.is_set():
                            try: x=q.get(timeout=.1)
                            except queue.Empty: self.receive(ser); continue
                            x=resample_poly(x,SR//g,rate//g).astype(np.float32); self.audio.append(x.copy()); process(x)
                    while not q.empty(): self.audio.append(resample_poly(q.get_nowait(),SR//g,rate//g).astype(np.float32))
                time.sleep(.15); self.receive(ser)
        except Exception as e: self.error=str(e)
        finally: self.done=True

st.set_page_config(page_title='TapLeak',layout='wide'); st.title('TapLeak - Every drip counts')
st.caption('SDG 6 | ESP32 inference | Continuous monitoring')
s=st.session_state.get('session'); active=s is not None and not s.done
ports=[p.device for p in serial.tools.list_ports.comports()]
port=st.text_input('COM port',ports[0] if ports else 'COM5',disabled=active)
mode=st.radio('Input',['Live microphone','Uploaded audio'],disabled=active)
devices={i:d for i,d in enumerate(sd.query_devices()) if d['max_input_channels']>0}
dev=st.selectbox('Microphone',list(devices),format_func=lambda i:devices[i]['name'],disabled=active) if devices else None
rate=int(devices[dev]['default_samplerate']) if dev is not None else SR
upload=st.file_uploader('Audio file',type=['wav','mp3','mp4','m4a'],disabled=active) if mode=='Uploaded audio' else None
gain=st.select_slider('Experimental input gain (1x matches training)',options=[1,2,4,8],value=1,disabled=active)
a,b=st.columns(2)
if a.button('Start detection',disabled=active):
    if mode=='Uploaded audio' and upload is None: st.error('Upload a file first.')
    elif mode=='Live microphone' and dev is None: st.error('No microphone found.')
    else:
        s=Session(); st.session_state.session=s; threading.Thread(target=s.run,args=(port,dev,rate,gain,(upload.name,upload.getvalue()) if upload else None),daemon=True).start(); st.rerun()
if b.button('Stop detection',disabled=not active): s.stop.set()
if st.button('Preview simulated call'): st.info('SIMULATED CALL: Please check the tap. No actual call placed.')
@st.fragment(run_every=0.5 if active else None)
def display():
    if s is None: return
    with s.lock: v=dict(s.latest); logs=list(s.logs); rows=list(s.rows); results=list(s.results)
    cols=st.columns(5); names=['Noise','Dripping','Running']; cols[0].metric('Audio class',names[v['cls']] if 'cls' in v else '-'); cols[1].metric('Confidence',v.get('confidence','-')); cols[2].metric('Moisture','Wet' if v.get('wet') else 'Dry' if 'wet' in v else '-'); cols[3].metric('Drips',v.get('drips',0)); cols[4].metric('Mic dBFS',v.get('rms_dbfs','-'))
    st.write('ADC:',v.get('adc','-'),'Raw model:',names[v['raw']] if 'raw' in v else '-')
    if s.alert: st.error('Leak alert latched | Simulated caretaker call'); st.write(results or ['External alert pending'])
    else: st.info('No confirmed alert')
    if s.error: st.error(s.error)
    st.write('Session complete' if s.done else 'Stopping...' if s.stop.is_set() else 'Monitoring live')
    st.code('\n'.join(logs),language=None)
    if rows: st.dataframe(rows,height=250)
    if s.done:
        st.download_button('Download full log','\n'.join(logs),'session.txt')
        if rows:
            out=io.StringIO(); w=csv.DictWriter(out,fieldnames=sorted(set().union(*(r.keys() for r in rows)))); w.writeheader(); w.writerows(rows); st.download_button('Download CSV',out.getvalue(),'detections.csv')
        if s.audio:
            y=np.concatenate(s.audio); out=io.BytesIO()
            with wave.open(out,'wb') as f: f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR); f.writeframes((np.clip(y,-1,1)*32767).astype('<i2').tobytes())
            st.audio(out.getvalue(),format='audio/wav'); st.download_button('Download full recording',out.getvalue(),'recording.wav')
        if active: st.rerun()
display()
