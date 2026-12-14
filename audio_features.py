import numpy as np
import librosa
SR=16000
WINDOW=4000
N_FEATURES=30
def extract_features(y):
    y=librosa.util.fix_length(np.asarray(y,dtype=np.float32).flatten(),size=WINDOW)
    m=librosa.feature.mfcc(y=y,sr=SR,n_mfcc=13,n_fft=512,hop_length=160,n_mels=40)
    rms=np.sqrt(np.mean(y*y))
    z=librosa.feature.zero_crossing_rate(y,frame_length=512,hop_length=160).mean()
    c=librosa.feature.spectral_centroid(y=y,sr=SR,n_fft=512,hop_length=160).mean()
    return np.concatenate([m.mean(1),m.std(1),[rms,z,c,np.max(np.abs(y))/(rms+1e-8)]]).astype(np.float32)
