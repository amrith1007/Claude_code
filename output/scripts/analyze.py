import subprocess, numpy as np, onnxruntime as ort, cv2, sys, json
RAW, M, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
T0, DUR, W, H = 3.15, 23.5, 1080, 662
cmd=['ffmpeg','-v','error','-ss',str(T0),'-t',str(DUR),'-i',RAW,'-vf','crop=1060:650:188:2,scale=1080:662,fps=30','-f','rawvideo','-pix_fmt','rgb24','-']
p=subprocess.Popen(cmd,stdout=subprocess.PIPE)
frames=[]
while True:
    b=p.stdout.read(W*H*3)
    if len(b)<W*H*3: break
    frames.append(np.frombuffer(b,np.uint8).reshape(H,W,3))
N=len(frames); print('frames',N)
vid=np.lib.format.open_memmap(OUT+'/frames.npy','w+',np.uint8,(N,H,W,3)); vid[:]=np.stack(frames); vid.flush(); del frames
sess=ort.InferenceSession(M+'/rvm.onnx',providers=['CPUExecutionProvider'])
rec=[np.zeros([1,1,1,1],np.float32)]*4; ds=np.array([0.4],np.float32)
alpha=np.lib.format.open_memmap(OUT+'/alpha.npy','w+',np.uint8,(N,H,W))
net=cv2.dnn.readNetFromCaffe(M+'/face.prototxt',M+'/face.caffemodel')
faces=[]
cuts=[13.44-T0,19.867-T0,22.0-T0,25.867-T0]
for i in range(N):
    t=i/30
    if any(abs(t-c)<1/60 for c in cuts): rec=[np.zeros([1,1,1,1],np.float32)]*4
    f=vid[i]
    src=(f.astype(np.float32)/255).transpose(2,0,1)[None]
    fgr,pha,*rec=sess.run(None,{'src':src,'r1i':rec[0],'r2i':rec[1],'r3i':rec[2],'r4i':rec[3],'downsample_ratio':ds})
    alpha[i]=(pha[0,0]*255).clip(0,255).astype(np.uint8)
    bgr=cv2.cvtColor(f,cv2.COLOR_RGB2BGR)
    net.setInput(cv2.dnn.blobFromImage(cv2.resize(bgr,(300,300)),1.0,(300,300),(104,177,123)))
    d=net.forward()[0,0]; best=None
    for det in d:
        if det[2]>0.5:
            x1,y1,x2,y2=(det[3:7]*[W,H,W,H]).tolist(); a=(x2-x1)*(y2-y1)
            if best is None or a>best[4]: best=[x1,y1,x2,y2,a,float(det[2])]
    faces.append(best)
    if i%60==0: print(i,best,flush=True)
alpha.flush(); json.dump(faces,open(OUT+'/faces.json','w'))
