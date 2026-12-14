"""Offline dialogue and music extraction. JSON stdout, diagnostics stderr."""
from time import perf_counter as clock
start=clock()
from isolate import *
import argparse,random,shutil,subprocess as sp,uuid,contextlib,tempfile
from fractions import Fraction
from importlib.metadata import version
import numpy as np, soundfile as sf, scipy.signal as sg
def db(v):return float(20*np.log10(max(float(abs(v)),1.e-9)))
def rms(x):return float(np.sqrt(np.mean(x*x,dtype=np.float64)))
def peak4(x):return max(float(abs(x).max()),float(abs(sg.resample_poly(x,4,1,axis=0)).max()))
def req(test,why):
 if not test: raise ValueError(why)
def cmd(args):
 q=sp.run(args,stdout=sp.PIPE,stderr=sp.PIPE)
 if q.returncode:raise ValueError(q.stderr.decode('utf8','replace')[-800:] or 'decoder failed')
 return q.stdout
def decode(src):
 req(not str(src).startswith(('\\\\','//')),'local drives only')
 original=os.path.abspath(src)
 src=extended(src).resolve(strict=True)
 req(not str(src).removeprefix('\\\\?\\').startswith(('\\\\','//','UNC\\')) and src.is_file(),'local file required')
 digest=sha(src)
 with tempfile.TemporaryDirectory(dir=D/'tmp') as td:
  p=src
  if len(str(p))>225:
   p=Path(td)/('source'+src.suffix)
   shutil.copyfile(src,p)
   req(sha(p)==digest,'long path staging failed')
  inp=['-v','error','-protocol_whitelist','file,pipe','-i',str(p)]
  streams=json.loads(cmd(['ffprobe',*inp,'-show_streams','-of','json']))['streams']
  aud=[s for s in streams if s['codec_type']=='audio']
  req(aud,'No audio stream')
  s=aud[0];n=s['channels'];c=min(n,2)
  b=cmd(['ffmpeg','-nostdin','-xerror',*inp,'-map','0:a:0','-vn','-ac',str(c),'-ar',str(R),'-f','f32le','pipe:1'])
  x=np.frombuffer(b,'<f4').reshape(-1,c).copy()
  raw=len(x);warn=[]
  if n>2:warn.append('FFmpeg stereo downmix: verify center/LFE and surround balance')
  if len(aud)>1:warn.append('Only the first audio stream is used')
  if float(s.get('start_time',0))!=0:warn.append('Track starts at decoded audio zero; check container time offset')
  # Respect the MP4 audio edit duration for AAC padding, never stretch to video length.
  duration=None
  if s.get('duration_ts') and s['duration_ts']>0:
   duration=round(Fraction(s['time_base'])*s['duration_ts']*R)
   if src.suffix.lower() in ('.mp4','.mov','.m4a') and s['codec_name']=='aac':
    if 0<raw-duration<=np.ceil(2048*R/int(s['sample_rate'])): x=x[:duration]
    elif abs(raw-duration)>1:warn.append('AAC duration differs from decoded length beyond padding allowance')
  req(len(x)>0 and np.isfinite(x).all(),'empty or nonfinite audio')
  meta=dict(input=original,input_sha256=digest,rate=R,channels_in=n,source_rate=int(s['sample_rate']),codec=s['codec_name'],video=any(q['codec_type']=='video' for q in streams),stream_index=s['index'],start_s=float(s.get('start_time',0)),stream_frames_at_44100=duration,raw_frames=raw,trimmed=raw-len(x),frames=len(x),seconds=len(x)/R,warnings=warn)
  return x,meta
def paths(model):
 allhash=read(D/'weights.json')
 names={'htdemucs_ft':['f7e0c4bc','d12395a8','92cfc3b6','04573f0d'],'htdemucs_6s':['5c90dfd2'],'MossFormer2_SE_48K':['moss/']}[model]
 result={}
 for name in names:
  k=next(k for k in allhash if k.startswith(name))
  p=D/'models'/k
  req(p.is_file() and sha(p)==allhash[k],f'Missing or corrupt weights: {p}')
  result[str(p)]=allhash[k]
 return result
def music(x,weights,device,a):
 import torch
 from demucs.apply import apply_model,BagOfModels
 from demucs.htdemucs import HTDemucs
 from demucs.states import load_model
 with torch.serialization.safe_globals([HTDemucs,Fraction,np.core.multiarray.scalar,np.dtype,type(np.dtype(np.float64)),type(np.dtype(np.float32)),type(np.dtype(np.int64))]):
  nets=[load_model(torch.load(p,map_location='cpu',weights_only=True)).eval() for p in weights]
 m=BagOfModels(nets,np.eye(4).tolist()) if len(nets)==4 else nets[0].to(device)
 req(m.samplerate==R and m.sources[:4]==['drums','bass','other','vocals'],'wrong model order')
 z=torch.from_numpy((np.repeat(x,2,axis=1) if x.shape[1]==1 else x).T.copy()).to(device)
 v=z.mean(0);std=v.std()
 if std<1e-7:std=z.std()
 req(std>1e-8,'silent or constant input')
 y=apply_model(m,((z-v.mean())/std)[None],device=device,shifts=a.shifts,overlap=a.overlap,split=True,progress=False,num_workers=0)[0]
 y=(y*std+v.mean()).cpu().numpy().transpose(0,2,1)
 if x.shape[1]==1:y=y.mean(2,keepdims=True)
 t=dict(zip(m.sources,y))
 if a.mode=='stems-2':return dict(vocals=t['vocals'],accompaniment=x-t['vocals'])
 if a.mode=='stems-4' and 'piano' in t:t['other']=t['other']+t.pop('piano')+t.pop('guitar')
 return t
def speech(x,weights,device,a):
 import torch,yaml,clearvoice
 from clearvoice.models.mossformer2_se.mossformer2_se_wrapper import MossFormer2_SE_48K
 from clearvoice.utils.decode import decode_one_audio_mossformer2_se_48k
 cfg=argparse.Namespace(**yaml.safe_load((Path(clearvoice.__file__).parent/'config/inference/MossFormer2_SE_48K.yaml').read_text()))
 model=MossFormer2_SE_48K(cfg).model
 sd=torch.load(next(iter(weights)),map_location='cpu',weights_only=True)
 model.load_state_dict({k.removeprefix('module.'):v for k,v in sd.get('model',sd).items()},strict=True)
 model.eval().to(device)
 z=sg.resample_poly(x[:,0].astype('float64'),160,147).astype('float32')
 def run(t):
  length=len(t)
  if length<48000:t=np.pad(t,(0,48000-length))
  o=decode_one_audio_mossformer2_se_48k(model,device,t[None],cfg)
  req(len(o)>=length,'short speech estimate')
  return o[:length]
 if a.profile=='single':y=run(z)
 else:
  # Centered overlap-add avoids the stock decoder's last partial 4-second window.
  win=12*48000;hop=win//2;w=np.hanning(win)
  p=np.pad(z,(hop,win),mode='reflect')
  y=np.zeros_like(p,dtype='float64');den=y.copy()
  for j in range(0,len(z)+hop,hop):
   t=slice(j,j+win)
   y[t]+=w*run(p[t]);den[t]+=w
  y=(y[hop:hop+len(z)]/den[hop:hop+len(z)])
 voice=sg.resample_poly(y,147,160)[:len(x),None]
 if a.profile=='protect':
  from scipy.ndimage import uniform_filter1d
  # Soft, bounded upward compression of the estimate only. No reference or raw mix reinjection.
  u=voice[:,0].astype('float64')
  e=np.sqrt(np.maximum(uniform_filter1d(u*u,1765),0)+1e-15)
  delta=20*np.log10(e/(np.percentile(e,90)+1e-10))
  lift=3*np.clip((-delta-10)/12,0,1)*np.clip((delta+42)/10,0,1)
  voice=voice*10**(uniform_filter1d(lift,1323)[:,None]/20)
 return dict(speech=voice,removed=x-voice)
def export(folder,t,x,meta):
 for k,y in t.items():
  req(y.shape==x.shape and np.isfinite(y).all(),f'{k}: invalid stem')
 scale=min(1.,.96/max(1e-8,max(peak4(y) for y in t.values())))
 tracks={};summ=np.zeros_like(x,dtype='float64')
 for k,y in t.items():
  p=folder/(k+'.wav')
  sf.write(p,scale*y,R,'PCM_24')
  v,r=sf.read(p,always_2d=True)
  err=float(abs(v-scale*y).max());peak=peak4(v)
  req(r==R and v.shape==x.shape and err<2e-7 and peak<1 and sf.info(p).subtype=='PCM_24','export verification failed')
  summ+=v/scale
  z=db(rms(v));rel=z-db(rms(x)*scale);flags=[]
  if z<=-60 or rel<=-35:flags.append('possible_empty')
  elif rel<=-20:flags.append('weak_check_other')
  if meta['mode']=='stems-4' and k in ('other','bass'):flags.append('compare_other_bass_by_ear')
  if meta['mode']=='stems-6' and k in ('piano','guitar','other','bass'):flags.append('compare_piano_other_guitar_bass_by_ear')
  if k=='removed':flags.append('listen_for_lost_speech_and_breaths')
  tracks[k]=dict(path=str(p),sha256=sha(p),frames=len(v),channels=v.shape[1],rms_dbfs=z,relative_db=rel,peak_dbfs=db(abs(v).max()),peak4_dbtp=db(peak),read_error=err,flags=flags)
 pairs=[]
 for i,(k,y) in enumerate(t.items()):
  for j,b in list(t.items())[:i]:
   rho=float(np.mean(y*b,dtype='float64')/(rms(y)*rms(b)+1e-16))
   pairs.append(dict(pair=[k,j],cosine=rho))
   if abs(rho)>=.25:
    for left,right in [(k,j),(j,k)]:tracks[left]['flags'].append('check_shared_signal:'+right)
 meta.update(common_gain=scale,tracks=tracks,pairs=pairs,sum_snr_db=db(rms(x))-db(rms(x-summ)),sum_max_error=float(abs(x-summ).max()))
def main(a):
 env=dict(code_sha256={k:sha(D/k) for k in ('split.py','isolate.py','weights.json')},python=sys.executable,version=sys.version,packages={k:version(k) for k in ['demucs','clearvoice','torch','torchaudio','numpy','scipy','soundfile']},ffmpeg=shutil.which('ffmpeg'),ffprobe=shutil.which('ffprobe'))
 req(env['ffmpeg'] and env['ffprobe'],'ffmpeg and ffprobe required')
 env['ffmpeg_build']=cmd(['ffmpeg','-version']).decode('utf8','replace').splitlines()[0]
 if a.check:
  import torch,clearvoice,demucs
  return dict(ok=True,env=env,gpu=torch.cuda.get_device_name() if torch.cuda.is_available() else None,weights={k:paths(k) for k in ['MossFormer2_SE_48K','htdemucs_ft','htdemucs_6s']})
 req(a.input and a.mode,'provide input and --mode')
 model='MossFormer2_SE_48K' if a.mode=='speech' else ('htdemucs_6s' if a.mode=='stems-6' or a.engine=='6s' else 'htdemucs_ft')
 req(a.mode!='speech' or a.engine=='auto','--engine applies only to music')
 req(a.mode=='speech' or a.profile=='context','--profile applies only to speech')
 req(not (a.engine=='ft' and a.mode=='stems-6'),'ft has no separate guitar or piano')
 req(0<=a.overlap<.9 and 0<=a.shifts<=8,'invalid overlap or shifts')
 x,m=decode(a.input)
 if a.mode=='speech':
  if x.shape[1]>1 and rms(x.mean(1))<.1*rms(x):m['warnings'].append('Mono fold-down nearly cancels; check polarity')
  x=x.mean(1,keepdims=True)
 m.update(mode=a.mode,env=env,export_channels=x.shape[1],input_rms_dbfs=db(rms(x)))
 if a.decode_only:return dict(ok=True,decode_only=True,**m)
 req(len(x)>=R//4 and rms(x)>1e-8,'need at least 250 ms of non-silent audio')
 import torch
 torch.set_num_threads(4);torch.manual_seed(428);random.seed(428);np.random.seed(428)
 dev=torch.device(('cuda:0' if torch.cuda.is_available() else 'cpu') if a.device=='auto' else a.device)
 if dev.type=='cuda':torch.cuda.init();torch.cuda.reset_peak_memory_stats(dev)
 w=paths(model)
 m.update(model=model,device=str(dev),hardware=torch.cuda.get_device_name(dev) if dev.type=='cuda' else 'CPU',weights=w,params=dict(profile=a.profile) if a.mode=='speech' else dict(shifts=a.shifts,overlap=a.overlap,seed=428))
 if a.mode=='speech':m['warnings'].append('Check overlapping vocals, numbers, negatives, breaths and final syllables against removed.wav')
 if a.mode=='stems-4':m['warnings'].append('Piano and guitar included in other; no independent piano')
 if a.mode=='stems-6':m['warnings'].append('Labels are estimates; compare piano against other and bass. No reference-free leakage verdict.')
 t0=clock()
 with torch.inference_mode():t=(speech if a.mode=='speech' else music)(x,w,dev,a)
 if dev.type=='cuda':torch.cuda.synchronize()
 m.update(load_infer_s=clock()-t0,peak_alloc_mib=torch.cuda.max_memory_allocated(dev)/2**20 if dev.type=='cuda' else None)
 folder=D/'runs'/(a.mode+'-'+uuid.uuid4().hex[:16]);folder.mkdir(parents=True,exist_ok=False)
 export(folder,t,x,m)
 req(sha(m['input'])==m['input_sha256'],'input changed')
 m.update(ok=True,summary=str(folder/'summary.json'),total_s=clock()-start)
 dump(folder/'summary.json',m)
 return m
if __name__=='__main__':
 class Parser(argparse.ArgumentParser):
  def error(self,message):raise ValueError(message)
 p=Parser(description=__doc__)
 p.add_argument('input',nargs='?')
 p.add_argument('--mode',choices=['speech','stems-2','stems-4','stems-6'])
 p.add_argument('--check',action='store_true');p.add_argument('--decode-only',action='store_true')
 p.add_argument('--engine',choices=['auto','ft','6s'],default='auto')
 p.add_argument('--device',choices=['auto','cpu','cuda:0'],default='auto')
 p.add_argument('--profile',choices=['single','context','protect'],default='context')
 p.add_argument('--shifts',type=int,default=1);p.add_argument('--overlap',type=float,default=.25)
 try:
  with contextlib.redirect_stdout(sys.stderr):result=main(p.parse_args())
  print(json.dumps(result,ensure_ascii=False,allow_nan=False))
 except Exception as e:
  import traceback;traceback.print_exc()
  print(json.dumps(dict(ok=False,error=type(e).__name__,detail=str(e)),ensure_ascii=False))
  sys.exit(1)
